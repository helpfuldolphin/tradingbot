from __future__ import annotations

import math
from typing import Any, Dict, Optional

from tradingbot.dataio.options import OratsClient

BASELINE_REFLEXIVITY = 50.0
OI_CHANGE_SCORE_SCALE = 5000.0
OI_MAX_IMPACT = 15.0


def consume_options_diagnostics(
    symbol: str,
    *,
    client: Optional[OratsClient] = None,
) -> Dict[str, Any]:
    """
    Fetch option diagnostics for ``symbol`` and merge them into a reflexivity score.

    Combines implied volatility percentile and daily open-interest change. The score
    is bounded between 0 and 100 to align with downstream consumers that treat the
    value as a percentile-like ranking.
    """

    client = client or OratsClient()

    iv_snapshot = client.iv_percentile_30d(symbol)
    oi_snapshot = client.oi_change_24h(symbol)
    skew_snapshot = client.skew_metrics(symbol)

    iv_percentile = _safe_float(iv_snapshot.get("iv_percentile_30d"))
    oi_change = _safe_float(oi_snapshot.get("oi_change_24h"))

    base_score = _clamp(iv_percentile if iv_percentile is not None else BASELINE_REFLEXIVITY, 0.0, 100.0)
    score = _clamp(base_score + _oi_to_score_delta(oi_change), 0.0, 100.0)

    return {
        "symbol": symbol,
        "iv_percentile_30d": iv_percentile,
        "oi_change_24h": oi_change,
        "reflexivity_score": score,
        "iv_snapshot": iv_snapshot,
        "oi_snapshot": oi_snapshot,
        "skew_snapshot": skew_snapshot,
    }


def _oi_to_score_delta(oi_change: Optional[float]) -> float:
    if oi_change is None:
        return 0.0
    return math.tanh(oi_change / OI_CHANGE_SCORE_SCALE) * OI_MAX_IMPACT


def _safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


__all__ = ["consume_options_diagnostics"]

