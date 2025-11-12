"""Position sizing utilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class RiskSizingResult:
    """Outputs from sizing logic."""

    size_shares: int
    risk_budget: float
    max_notional: float


DEFAULT_ACCOUNT_EQUITY = 1_000_000.0
DEFAULT_RISK_FRACTION = 0.005  # 50 bps of equity
MIN_CONFIDENCE_FLOOR = 0.35
MAX_POSITION_NOTIONAL = DEFAULT_ACCOUNT_EQUITY * 0.1  # 10% of book
MIN_SHARES = 1


def _sanitize(value: Optional[float], fallback: float) -> float:
    if value is None:
        return fallback
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def size_position(
    *,
    symbol: str,
    entry: float,
    stop: Optional[float],
    atr: float,
    regime_confidence: Optional[float],
    risk_fraction: float = DEFAULT_RISK_FRACTION,
    account_equity: float = DEFAULT_ACCOUNT_EQUITY,
) -> RiskSizingResult:
    """
    Determine deterministic size and risk budget for a candidate.

    Parameters
    ----------
    symbol:
        Security identifier (unused but kept for signature parity with Cursor I).
    entry:
        Proposed entry price.
    stop:
        Protective stop level. If absent, ATR is used for per-share risk.
    atr:
        Average true range used to bound minimum per-share risk.
    regime_confidence:
        Confidence score from the macro regime snapshot (0-1).
    risk_fraction:
        Fraction of equity to risk on a position before confidence adjustment.
    account_equity:
        Nominal equity used for sizing calculations.
    """

    _ = symbol  # maintained for forward compatibility

    entry_price = max(_sanitize(entry, 0.01), 0.01)
    stop_price = _sanitize(stop, None)
    atr_value = max(_sanitize(atr, entry_price * 0.02), 0.01)

    if stop_price is None or stop_price <= 0.0:
        per_share_risk = atr_value
    else:
        per_share_risk = max(abs(entry_price - stop_price), atr_value * 0.5)

    confidence = _sanitize(regime_confidence, MIN_CONFIDENCE_FLOOR)
    confidence = max(MIN_CONFIDENCE_FLOOR, min(confidence, 1.0))

    base_risk_budget = account_equity * max(risk_fraction, 0.0005)
    risk_budget = base_risk_budget * confidence

    if per_share_risk <= 0.0:
        per_share_risk = atr_value

    shares = int(risk_budget / per_share_risk)
    shares = max(shares, MIN_SHARES)

    notional = shares * entry_price
    if notional > MAX_POSITION_NOTIONAL:
        scale = MAX_POSITION_NOTIONAL / notional
        shares = max(int(shares * scale), MIN_SHARES)
        notional = shares * entry_price

    risk_budget = round(shares * per_share_risk, 2)

    return RiskSizingResult(size_shares=shares, risk_budget=risk_budget, max_notional=round(notional, 2))


__all__ = ["RiskSizingResult", "size_position"]
"""
Position sizing helpers with deterministic per-trade and portfolio risk caps.

These utilities avoid side-effects and depend only on plain inputs so they can
be dropped into both real-time engines and unit tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from math import sqrt
from typing import Iterable, Mapping

import numpy as np

PER_TRADE_RISK_CAP = Decimal("0.0125")  # 1.25% of deployable capital
PORTFOLIO_VAR_LIMIT = Decimal("0.08")  # 8% of equity via RMS aggregation


class SizingError(ValueError):
    """Raised when sizing inputs are invalid or insufficient."""


@dataclass(frozen=True)
class PositionRisk:
    """Normalized representation of a position's VaR contribution."""

    symbol: str
    notional: float
    var_fraction: float

    @property
    def var_dollars(self) -> float:
        return abs(self.notional) * max(0.0, self.var_fraction)


def _to_decimal(value: float | int | Decimal, name: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise SizingError(f"{name} must be a finite number (got {value!r})") from exc


def _is_nan(value: float | int | Decimal) -> bool:
    if isinstance(value, Decimal):
        return False
    return bool(np.isnan(value)) if isinstance(value, float) else False


def size_by_risk_cap(
    price: float,
    stop: float,
    capital: float,
    per_trade_risk: float = float(PER_TRADE_RISK_CAP),
) -> int:
    """
    Compute the maximum whole-share position that respects the per-trade risk cap.

    Parameters
    ----------
    price:
        Intended entry price.
    stop:
        Protective stop price.  Must differ from ``price`` to define per-share risk.
    capital:
        Available deployable capital (portfolio equity or cash allocation).
    per_trade_risk:
        Fractional cap of capital to risk per trade (default 1.25%).

    Returns
    -------
    int
        Share count such that the mark-to-stop loss does not exceed the cap.

    Examples
    --------
    >>> from tradingbot.risk.sizing import size_by_risk_cap
    >>> size_by_risk_cap(price=50.0, stop=47.5, capital=250000)
    1250
    """

    if any(map(_is_nan, (price, stop, capital, per_trade_risk))):
        raise SizingError("inputs must be finite numbers")

    price_dec = _to_decimal(price, "price")
    stop_dec = _to_decimal(stop, "stop")
    capital_dec = _to_decimal(capital, "capital")
    risk_cap_dec = _to_decimal(per_trade_risk, "per_trade_risk")

    if price_dec <= 0 or capital_dec <= 0:
        return 0

    if risk_cap_dec <= 0 or risk_cap_dec > Decimal("0.10"):
        raise SizingError("per_trade_risk must be in (0, 0.10]")

    per_share_risk = abs(price_dec - stop_dec)
    if per_share_risk == 0:
        return 0

    risk_budget = capital_dec * risk_cap_dec
    if risk_budget <= 0:
        return 0

    shares = (risk_budget / per_share_risk).quantize(Decimal("1"), rounding=ROUND_DOWN)
    if shares < 0:
        return 0
    return int(shares)


def portfolio_var_guard(
    existing_positions: Iterable[Mapping[str, float]],
    candidate: Mapping[str, float],
    *,
    portfolio_var_limit: float | None = None,
) -> bool:
    """
    Enforce a portfolio VaR cap with RMS aggregation.

    ``existing_positions`` and ``candidate`` must expose the following keys:

    * ``symbol`` – identifier used for logging (string)
    * ``price`` – latest mark or entry price
    * ``shares`` – signed share count (positive for long, negative for short)
    * ``var`` – one-day VaR fraction (0.04 == 4% of notional)
    * ``capital`` – **candidate only**; total deployable equity for evaluating limits

    Parameters
    ----------
    existing_positions:
        Iterable of position mappings.
    candidate:
        Proposed position mapping containing at least the keys listed above.
    portfolio_var_limit:
        Optional override for the VaR fraction limit (defaults to :data:`PORTFOLIO_VAR_LIMIT`).

    Returns
    -------
    bool
        ``True`` if the portfolio VaR (existing + candidate) stays within the limit.

    Examples
    --------
    >>> from tradingbot.risk.sizing import portfolio_var_guard
    >>> current = [{"symbol": "AAA", "price": 100.0, "shares": 500, "var": 0.03}]
    >>> proposal = {"symbol": "BBB", "price": 50.0, "shares": 800, "var": 0.04, "capital": 200000}
    >>> portfolio_var_guard(current, proposal)
    True
    """

    limit = Decimal(str(portfolio_var_limit)) if portfolio_var_limit is not None else PORTFOLIO_VAR_LIMIT
    if limit <= 0 or limit > Decimal("0.25"):
        raise SizingError("portfolio_var_limit must be in (0, 0.25]")

    capital = candidate.get("capital")
    if capital is None or capital <= 0:
        raise SizingError("candidate must include positive 'capital'")

    candidate_risk = _position_risk(candidate)
    total_risks = [candidate_risk.var_dollars]

    for position in existing_positions:
        total_risks.append(_position_risk(position).var_dollars)

    portfolio_var = sqrt(sum(risk ** 2 for risk in total_risks))
    limit_dollars = float(capital) * float(limit)
    return portfolio_var <= limit_dollars


def _position_risk(position: Mapping[str, float]) -> PositionRisk:
    try:
        symbol = str(position.get("symbol", "UNKNOWN"))
        price = float(position["price"])
        shares = float(position["shares"])
        var_fraction = float(position["var"])
    except KeyError as exc:
        raise SizingError(f"position missing required key: {exc}") from exc
    except (TypeError, ValueError) as exc:
        raise SizingError("position fields must be numeric") from exc

    notional = price * shares
    return PositionRisk(symbol=symbol, notional=notional, var_fraction=var_fraction)


__all__ = ["size_by_risk_cap", "portfolio_var_guard", "SizingError", "PositionRisk"]

