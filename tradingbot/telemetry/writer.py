from __future__ import annotations

import json
from datetime import datetime
from typing import Iterable, Mapping, MutableMapping, Sequence

from sqlalchemy import text
from sqlalchemy.orm import Session

from tradingbot.db.session import get_session

CandidatePayload = Mapping[str, object]
TradePayload = Mapping[str, object]

_CANDIDATE_COLUMNS: Sequence[str] = (
    "ts",
    "symbol",
    "edge",
    "direction",
    "entry",
    "stop",
    "tp",
    "size_shares",
    "risk_budget",
    "evidence_score",
    "reflexivity_score",
    "metrics",
    "rationale",
    "synthesis_reasoning",
)

_TRADE_COLUMNS: Sequence[str] = (
    "trade_id",
    "opened_at",
    "closed_at",
    "symbol",
    "direction",
    "entry",
    "stop",
    "tp",
    "size_shares",
    "pnl",
    "notes",
)


def _ensure_sequence(payload: CandidatePayload | Iterable[CandidatePayload]) -> list[CandidatePayload]:
    if isinstance(payload, Mapping):
        return [payload]
    return list(payload)


def _serialise_payload(payload: MutableMapping[str, object], interesting_keys: Iterable[str]) -> None:
    for key in interesting_keys:
        if key not in payload:
            continue
        value = payload[key]
        if value is None:
            continue
        if key == "metrics" and not isinstance(value, str):
            payload[key] = json.dumps(value)


def write_candidates(
    candidates: Sequence[CandidatePayload] | CandidatePayload,
    *,
    session: Session | None = None,
) -> None:
    """
    Insert or update candidate proposals captured during synthesis.

    Each payload must include the composite primary key fields:
    ``ts``, ``symbol``, ``edge`` and ``direction``.
    """
    payloads = _ensure_sequence(candidates)
    if not payloads:
        return

    for payload in payloads:
        if not all(key in payload for key in ("ts", "symbol", "edge", "direction", "entry")):
            missing = {"ts", "symbol", "edge", "direction", "entry"} - payload.keys()
            raise ValueError(f"Candidate payload missing required fields: {missing}")

    ctx = session if session is not None else get_session()
    owns_session = session is None
    try:
        if owns_session:
            with ctx as managed_session:
                _write_candidates_impl(managed_session, payloads)
        else:
            _write_candidates_impl(ctx, payloads)  # type: ignore[arg-type]
    finally:
        if owns_session:
            return


def _write_candidates_impl(session: Session, payloads: Sequence[CandidatePayload]) -> None:
    stmt = text(
        """
        INSERT INTO candidates (
            ts,
            symbol,
            edge,
            direction,
            entry,
            stop,
            tp,
            size_shares,
            risk_budget,
            evidence_score,
            reflexivity_score,
            metrics,
            rationale,
            synthesis_reasoning
        ) VALUES (
            :ts,
            :symbol,
            :edge,
            :direction,
            :entry,
            :stop,
            :tp,
            :size_shares,
            :risk_budget,
            :evidence_score,
            :reflexivity_score,
            :metrics,
            :rationale,
            :synthesis_reasoning
        )
        ON CONFLICT (ts, symbol, edge, direction)
        DO UPDATE SET
            entry = excluded.entry,
            stop = excluded.stop,
            tp = excluded.tp,
            size_shares = excluded.size_shares,
            risk_budget = excluded.risk_budget,
            evidence_score = excluded.evidence_score,
            reflexivity_score = excluded.reflexivity_score,
            metrics = excluded.metrics,
            rationale = excluded.rationale,
            synthesis_reasoning = excluded.synthesis_reasoning
        """
    )

    for payload in payloads:
        mutable_payload: dict[str, object | None] = {
            key: payload.get(key) for key in _CANDIDATE_COLUMNS
        }
        _serialise_payload(mutable_payload, ("metrics",))
        session.execute(stmt, mutable_payload)


def open_trade(
    trade: TradePayload,
    *,
    session: Session | None = None,
) -> None:
    """
    Record a live trade.

    ``trade`` must include ``trade_id``, ``opened_at``, ``symbol``,
    ``direction`` and ``entry``.
    """
    required = {"trade_id", "opened_at", "symbol", "direction", "entry"}
    missing = required - trade.keys()
    if missing:
        raise ValueError(f"Trade payload missing required fields: {missing}")

    ctx = session if session is not None else get_session()
    owns_session = session is None
    try:
        if owns_session:
            with ctx as managed_session:
                _open_trade_impl(managed_session, trade)
        else:
            _open_trade_impl(ctx, trade)  # type: ignore[arg-type]
    finally:
        if owns_session:
            return


def _open_trade_impl(session: Session, trade: TradePayload) -> None:
    payload = {key: trade.get(key) for key in _TRADE_COLUMNS}
    stmt = text(
        """
        INSERT INTO trades (
            trade_id,
            opened_at,
            closed_at,
            symbol,
            direction,
            entry,
            stop,
            tp,
            size_shares,
            pnl,
            notes
        ) VALUES (
            :trade_id,
            :opened_at,
            :closed_at,
            :symbol,
            :direction,
            :entry,
            :stop,
            :tp,
            :size_shares,
            :pnl,
            :notes
        )
        ON CONFLICT (trade_id)
        DO UPDATE SET
            opened_at = excluded.opened_at,
            closed_at = excluded.closed_at,
            symbol = excluded.symbol,
            direction = excluded.direction,
            entry = excluded.entry,
            stop = excluded.stop,
            tp = excluded.tp,
            size_shares = excluded.size_shares,
            pnl = excluded.pnl,
            notes = excluded.notes
        """
    )
    session.execute(stmt, payload)


def close_trade(
    trade_id: str,
    *,
    closed_at: datetime | None = None,
    pnl: float | None = None,
    notes: str | None = None,
    session: Session | None = None,
) -> None:
    """
    Update an existing trade with closure metadata.
    """
    if not trade_id:
        raise ValueError("trade_id is required to close a trade.")

    columns_to_update = {
        "closed_at": closed_at or datetime.utcnow(),
        "pnl": pnl,
        "notes": notes,
    }
    filtered_updates = {k: v for k, v in columns_to_update.items() if v is not None}
    if not filtered_updates:
        filtered_updates["closed_at"] = datetime.utcnow()

    assignments = ", ".join(f"{column} = :{column}" for column in filtered_updates)
    stmt = text(
        f"""
        UPDATE trades
        SET {assignments}
        WHERE trade_id = :trade_id
        """
    )
    filtered_updates["trade_id"] = trade_id

    ctx = session if session is not None else get_session()
    owns_session = session is None
    try:
        if owns_session:
            with ctx as managed_session:
                managed_session.execute(stmt, filtered_updates)
        else:
            ctx.execute(stmt, filtered_updates)  # type: ignore[arg-type]
    finally:
        if owns_session:
            return


