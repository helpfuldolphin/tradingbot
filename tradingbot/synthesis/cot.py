"""Chain-of-thought synthesis helpers."""

from __future__ import annotations

from typing import Any, Mapping, Sequence


def _format_float(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{digits}f}"


def _format_sequence(values: Sequence[str] | None, fallback: str = "none") -> str:
    if not values:
        return fallback
    return ", ".join(str(item) for item in values if item)


def generate_synthesis_cot(ticket: Mapping[str, Any]) -> str:
    """
    Build a deterministic reasoning string for a proposed candidate ticket.

    Parameters
    ----------
    ticket:
        Mapping containing the synthesized ticket fields produced in
        ``tradingbot.synthesis.tickets.build_candidates``.
    """

    symbol = ticket.get("symbol", "UNKNOWN")
    edge = ticket.get("edge", "unspecified-edge")
    direction = ticket.get("direction", "flat").upper()

    entry = _format_float(ticket.get("entry"))
    stop = _format_float(ticket.get("stop"))
    tp = _format_float(ticket.get("tp"))

    scores = ticket.get("scores", {})
    evidence_score = scores.get("evidence", "n/a")
    reflexivity_score = scores.get("reflexivity", "n/a")

    metrics = ticket.get("metrics", {})
    atr = _format_float(metrics.get("atr"))
    var_1d = _format_float(metrics.get("var_1d"), digits=4)

    evidence_ctx = ticket.get("evidence", {})
    highlights = _format_sequence(evidence_ctx.get("highlights"))
    evidence_text = evidence_ctx.get("text", "")

    regime = ticket.get("regime", {}) or {}
    regime_label = regime.get("label", "unknown-regime")
    regime_confidence = regime.get("confidence", "n/a")
    regime_macro = regime.get("macro_theme", "n/a")
    regime_vol = regime.get("volatility_regime", "n/a")

    risk_budget = _format_float(ticket.get("risk_budget"))
    size_shares = ticket.get("size_shares", "n/a")

    context = ticket.get("context", {}) or {}
    mention_count = context.get("mention_count", "n/a")
    buzz_rank = context.get("buzz_rank", "n/a")

    evidence_clause = (
        f"Classifier evidence {evidence_score}/100 with highlights {highlights}."
    )
    if evidence_text:
        evidence_clause += f" Source note: {evidence_text}"

    return (
        f"{symbol} {direction} via {edge} edge. "
        f"Structure: entry {entry}, stop {stop}, tp {tp}, size {size_shares}, risk {risk_budget}. "
        f"{evidence_clause} "
        f"Reflexivity {reflexivity_score}/100 (mentions {mention_count}, buzz {buzz_rank}). "
        f"Regime {regime_label} ({regime_macro}, vol {regime_vol}) confidence {regime_confidence}. "
        f"Risk metrics ATR {atr}, VAR1d {var_1d}."
    )


__all__ = ["generate_synthesis_cot"]

