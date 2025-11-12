"""Candidate ticket construction pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from tradingbot.db.models import Candidate, FilingNLP, Regime, WSBSignal
from tradingbot.db.session import get_session
from tradingbot.signals.nlp_ai_microcap import evidence_score

from .cot import generate_synthesis_cot

LOGGER = logging.getLogger(__name__)


@dataclass
class SignalSnapshot:
    """Container for a pre-processed signal record."""

    symbol: str
    signal: WSBSignal
    filing: Optional[FilingNLP]


def _select_top_signals(session: Session, limit: int) -> List[SignalSnapshot]:
    """Select a ranked list of unique-symbol signals."""

    candidates: List[WSBSignal] = (
        session.execute(
            select(WSBSignal).order_by(WSBSignal.captured_at.desc()).limit(limit * 5)
        )
        .scalars()
        .all()
    )

    ranked = sorted(
        candidates,
        key=lambda item: (
            float(item.buzz_rank or 0.0),
            int(item.mention_count or 0),
            float(item.sentiment_score or 0.0),
            item.captured_at,
        ),
        reverse=True,
    )

    snapshots: List[SignalSnapshot] = []
    seen: set[str] = set()
    for signal in ranked:
        if signal.symbol in seen:
            continue
        filing = (
            session.execute(
                select(FilingNLP)
                .where(FilingNLP.symbol == signal.symbol)
                .order_by(FilingNLP.filed_at.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
        snapshots.append(SignalSnapshot(symbol=signal.symbol, signal=signal, filing=filing))
        seen.add(signal.symbol)
        if len(snapshots) >= limit:
            break

    return snapshots


def _latest_regime(session: Session) -> Optional[Regime]:
    return (
        session.execute(select(Regime).order_by(Regime.as_of.desc()).limit(1))
        .scalars()
        .first()
    )


def _extract_reference_price(payload: Mapping[str, Any] | None) -> float:
    if not payload:
        return 10.0
    candidates = ("last_price", "close", "price", "reference_price")
    for key in candidates:
        value = payload.get(key)
        if value is None:
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return 10.0


def _compute_metrics(signal: WSBSignal, reference_price: float) -> Dict[str, float]:
    mention_component = max(float(signal.mention_count or 0), 0.0) * 0.01
    buzz_component = max(float(signal.buzz_rank or 0.0), 0.0) * 0.05
    base_atr = max(reference_price * 0.02, 0.25)
    atr = round(base_atr + mention_component + buzz_component, 4)
    if reference_price <= 0:
        var_1d = 0.0
    else:
        var_1d = round((atr / reference_price) ** 2, 6)
    return {"atr": atr, "var_1d": var_1d}


def _compute_reflexivity(signal: WSBSignal) -> int:
    mention_score = min(int(signal.mention_count or 0), 100)
    sentiment_component = int(round(float(signal.sentiment_score or 0.0) * 20))
    buzz_component = int(round(float(signal.buzz_rank or 0.0) * 10))
    raw_score = mention_score + sentiment_component + buzz_component
    return max(0, min(raw_score, 100))


def _classify_evidence(filing: Optional[FilingNLP]) -> Dict[str, Any]:
    if not filing:
        return {"score": 0, "probability": 0.0, "highlights": [], "matched_terms": {}, "text": ""}

    text_candidates = [filing.summary, filing.headline]
    texts = [text for text in text_candidates if text]
    if not texts:
        return {"score": 0, "probability": 0.0, "highlights": [], "matched_terms": {}, "text": ""}

    results = evidence_score(texts[:1])
    evidence = results[0] if results else {}
    return {
        "score": int(evidence.get("score", 0) or 0),
        "probability": float(evidence.get("probability", 0.0) or 0.0),
        "highlights": evidence.get("highlights", []) or [],
        "matched_terms": evidence.get("matched_terms", {}) or {},
        "text": texts[0],
    }


def parameterize(symbol: str, edge: str, context: Mapping[str, Any]) -> Dict[str, float]:
    reference_price = float(context.get("reference_price", 10.0) or 10.0)
    atr = float(context.get("metrics", {}).get("atr", reference_price * 0.02))
    direction = context.get("direction", "long")

    risk_multiple = 1.5
    reward_multiple = 2.5

    if direction == "short":
        entry = reference_price - 0.1 * atr
        stop = reference_price + risk_multiple * atr
        tp = max(reference_price - reward_multiple * atr, 0.01)
    else:
        entry = reference_price + 0.1 * atr
        stop = max(reference_price - risk_multiple * atr, 0.01)
        tp = reference_price + reward_multiple * atr

    return {
        "entry": round(entry, 4),
        "stop": round(stop, 4),
        "tp": round(tp, 4),
    }


def _default_risk_budget(entry: float, stop: Optional[float]) -> float:
    if stop is None or stop <= 0:
        return 0.0
    per_share = abs(entry - stop)
    return round(per_share * 100.0, 2)


def _trigger_premortem(ticket: Mapping[str, Any]) -> Mapping[str, Any]:
    try:
        from tradingbot.synthesis import premortem as premortem_module  # type: ignore
    except ImportError:
        LOGGER.debug("Premortem hook unavailable (module missing).")
        return {"status": "unavailable"}

    hook = getattr(premortem_module, "run_premortem_analysis", None)
    if not callable(hook):
        LOGGER.warning("Premortem hook missing callable `run_premortem_analysis`.")
        return {"status": "unavailable"}

    try:
        result = hook(ticket)
    except NotImplementedError:
        LOGGER.info("Premortem hook not implemented yet; returning pending status.")
        return {"status": "pending"}
    except Exception as exc:  # pragma: no cover - defensive logging
        LOGGER.exception("Premortem hook failed", exc_info=exc)
        return {"status": "error", "detail": str(exc)}

    if isinstance(result, Mapping):
        return result
    if isinstance(result, (list, tuple)):
        return {"status": "ok", "items": list(result)}
    return {"status": "ok", "detail": result}


def build_candidates(limit: int = 5, session: Session | None = None) -> List[MutableMapping[str, Any]]:
    """
    Build candidate tickets that blend evidence/reflexivity scores with the current regime.
    """

    close_session = False
    if session is None:
        session_manager = get_session()
        session = session_manager.__enter__()
        close_session = True
    else:
        session_manager = None

    try:
        snapshots = _select_top_signals(session, limit)
        current_regime = _latest_regime(session)

        regime_payload = (
            {
                "id": current_regime.regime_id,
                "label": current_regime.regime_label,
                "macro_theme": current_regime.macro_theme,
                "volatility_regime": current_regime.volatility_regime,
                "liquidity_env": current_regime.liquidity_env,
                "confidence": float(current_regime.confidence or 0.0),
                "as_of": current_regime.as_of,
            }
            if current_regime
            else {
                "id": None,
                "label": "unknown",
                "macro_theme": None,
                "volatility_regime": None,
                "liquidity_env": None,
                "confidence": None,
                "as_of": None,
            }
        )

        tickets: List[MutableMapping[str, Any]] = []
        for snapshot in snapshots:
            signal = snapshot.signal
            filing = snapshot.filing

            evidence = _classify_evidence(filing)
            reflexivity_score = _compute_reflexivity(signal)
            reference_price = _extract_reference_price(signal.raw_payload or {})
            metrics = _compute_metrics(signal, reference_price)
            direction = "short" if (signal.sentiment_score or 0.0) < 0 else "long"
            edge = "ai_workflow_reflexivity"

            parameter_context = {
                "reference_price": reference_price,
                "metrics": metrics,
                "direction": direction,
                "signal": signal,
                "evidence": evidence,
            }
            trade_levels = parameterize(signal.symbol, edge, parameter_context)

            risk_budget = _default_risk_budget(
                trade_levels["entry"], trade_levels.get("stop")
            )

            ticket: MutableMapping[str, Any] = {
                "ts": datetime.utcnow().replace(microsecond=0),
                "symbol": signal.symbol,
                "edge": edge,
                "direction": direction,
                "entry": trade_levels["entry"],
                "stop": trade_levels["stop"],
                "tp": trade_levels["tp"],
                "size_shares": 100,
                "risk_budget": risk_budget,
                "scores": {
                    "evidence": evidence["score"],
                    "reflexivity": reflexivity_score,
                },
                "metrics": metrics,
                "regime": regime_payload,
                "context": {
                    "signal_id": signal.signal_id,
                    "captured_at": signal.captured_at,
                    "mention_count": signal.mention_count,
                    "sentiment_score": signal.sentiment_score,
                    "buzz_rank": signal.buzz_rank,
                },
                "evidence": evidence,
                "rationale": filing.summary if filing and filing.summary else None,
            }

            ticket["synthesis"] = generate_synthesis_cot(ticket)
            ticket["premortem"] = _trigger_premortem(ticket)

            tickets.append(ticket)

        return tickets
    finally:
        if close_session and session_manager is not None:
            session_manager.__exit__(None, None, None)


def persist_candidates(candidates: Iterable[Mapping[str, Any]]) -> None:
    with get_session() as session:
        for item in candidates:
            model = Candidate(
                ts=item["ts"],
                symbol=item["symbol"],
                edge=item["edge"],
                direction=item["direction"],
                entry=item["entry"],
                stop=item.get("stop"),
                tp=item.get("tp"),
                size_shares=item.get("size_shares"),
                risk_budget=item.get("risk_budget"),
                evidence_score=item.get("scores", {}).get("evidence"),
                reflexivity_score=item.get("scores", {}).get("reflexivity"),
                metrics=item.get("metrics", {}),
                rationale=item.get("rationale"),
                synthesis_reasoning=item.get("synthesis"),
            )
            session.merge(model)


__all__ = ["build_candidates", "parameterize", "persist_candidates"]

