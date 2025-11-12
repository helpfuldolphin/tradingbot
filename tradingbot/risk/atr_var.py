"""
Volatility estimators for the risk engine.

The helpers below build on top of the Polygon market adapter and internal price
utilities.  They provide deterministic, dependency-injectable entry points for
computing Average True Range (ATR) and historical Value-at-Risk (VaR) metrics
used by downstream sizing and guardrails.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import NormalDist
from typing import Iterable, Optional, Protocol

import numpy as np
import pandas as pd
from pandas import DataFrame, Series

from tradingbot.dataio import PolygonClient, PolygonClientError
from tradingbot.utils.prices import compute_atr, compute_returns

MIN_HS_SAMPLES = 30
DEFAULT_VaR_LOOKBACK = 252
DEFAULT_BOOTSTRAP_SIMS = 5000


class MarketDataClient(Protocol):
    """Protocol subset expected from the market adapter."""

    def get_daily_ohlc(self, symbol: str, start: date, end: date) -> DataFrame:
        ...


class RiskComputationError(RuntimeError):
    """Raise when a risk metric cannot be produced."""


@dataclass(frozen=True)
class ATRResult:
    """Container exposing the ATR value and lookback used."""

    value: float
    lookback: int


def _resolve_client(client: Optional[MarketDataClient]) -> MarketDataClient:
    return client or PolygonClient()


def atr(symbol: str, lookback: int = 14, client: Optional[MarketDataClient] = None) -> float:
    """
    Compute the Average True Range for ``symbol`` using Polygon daily bars.

    Parameters
    ----------
    symbol:
        Ticker symbol understood by the configured Polygon client.
    lookback:
        ATR lookback window in trading days. Must be positive.
    client:
        Optional market data client.  When omitted the Polygon adapter is used.

    Returns
    -------
    float
        Latest ATR value expressed in price units.

    Raises
    ------
    ValueError
        If inputs are invalid or insufficient data is returned.
    RiskComputationError
        When the market adapter fails to provide enough bars.

    Examples
    --------
    >>> import pandas as pd
    >>> from tradingbot.risk.atr_var import atr
    >>> class StaticClient:
    ...     def get_daily_ohlc(self, symbol, start, end):
    ...         return pd.DataFrame(
    ...             {"high": [11.0, 11.5, 12.0], "low": [10.0, 10.5, 11.0], "close": [10.5, 11.0, 11.5]}
    ...         )
    >>> atr("FAKE", lookback=3, client=StaticClient())
    1.0
    """

    if not symbol:
        raise ValueError("symbol must be provided")
    if lookback <= 0:
        raise ValueError("lookback must be positive")

    client = _resolve_client(client)
    end_date = datetime.utcnow().date()
    # Request a generous window to tolerate holidays/weekends.
    start_date = end_date - timedelta(days=lookback * 3)

    try:
        df = client.get_daily_ohlc(symbol, start_date, end_date)
    except PolygonClientError as exc:
        raise RiskComputationError(str(exc)) from exc

    if df is None or df.empty:
        raise RiskComputationError("market adapter returned no data")

    required_cols = {"high", "low", "close"}
    missing = required_cols - set(df.columns)
    if missing:
        raise RiskComputationError(f"missing required OHLC columns: {sorted(missing)}")

    atr_series = compute_atr(df, n=lookback).dropna()
    if atr_series.empty:
        raise RiskComputationError(
            f"insufficient bars to compute ATR (need {lookback}, have {len(df)})"
        )
    return float(atr_series.iloc[-1])


def historical_var(
    symbol: str,
    horizon: int = 1,
    conf: float = 0.95,
    *,
    client: Optional[MarketDataClient] = None,
    lookback: int = DEFAULT_VaR_LOOKBACK,
    bootstrap_sims: int = DEFAULT_BOOTSTRAP_SIMS,
    rng: Optional[np.random.Generator] = None,
) -> float:
    """
    Compute a horizon-adjusted historical Value-at-Risk for ``symbol``.

    The function first attempts a Historical Simulation (HS) bootstrap.  If the
    sample is too small (less than ``MIN_HS_SAMPLES``), it falls back to a
    Gaussian approximation using the sample mean and standard deviation.

    Parameters
    ----------
    symbol:
        Ticker symbol understood by the configured Polygon client.
    horizon:
        Number of trading days to project. Must be positive.
    conf:
        Confidence level in (0, 1). 0.95 implies a 95% one-tailed VaR.
    client:
        Optional market data client.  When omitted the Polygon adapter is used.
    lookback:
        Number of daily bars requested for return estimation.
    bootstrap_sims:
        Number of bootstrap paths used during HS. Ignored for Gaussian fallback.
    rng:
        Optional NumPy random generator to provide deterministic bootstrap paths.

    Returns
    -------
    float
        Positive loss estimate expressed as a fraction of spot (e.g., 0.04 == 4%).

    Raises
    ------
    ValueError
        If inputs fall outside admissible ranges.
    RiskComputationError
        When the market adapter fails or VaR cannot be estimated.

    Examples
    --------
    >>> import numpy as np
    >>> import pandas as pd
    >>> from tradingbot.risk.atr_var import historical_var
    >>> class RampClient:
    ...     def get_daily_ohlc(self, symbol, start, end):
    ...         closes = np.linspace(100, 120, 60)
    ...         return pd.DataFrame({"close": closes, "high": closes, "low": closes})
    >>> historical_var("FAKE", horizon=1, client=RampClient(), rng=np.random.default_rng(0))
    0.0
    """

    if not symbol:
        raise ValueError("symbol must be provided")
    if horizon <= 0:
        raise ValueError("horizon must be positive")
    if not 0 < conf < 1:
        raise ValueError("conf must be in (0, 1)")
    if lookback <= 1:
        raise ValueError("lookback must be greater than 1")
    if bootstrap_sims < 0:
        raise ValueError("bootstrap_sims must be non-negative")

    client = _resolve_client(client)
    rng = rng or np.random.default_rng()

    end_date = datetime.utcnow().date()
    start_date = end_date - timedelta(days=int(lookback * 1.5))

    try:
        df = client.get_daily_ohlc(symbol, start_date, end_date)
    except PolygonClientError as exc:
        raise RiskComputationError(str(exc)) from exc

    if df is None or df.empty or "close" not in df:
        raise RiskComputationError("market adapter returned no close prices for VaR")

    returns = compute_returns(df).dropna()
    if returns.empty:
        raise RiskComputationError("insufficient returns to estimate VaR")

    var_loss = _historical_simulation_var(
        returns,
        horizon=horizon,
        conf=conf,
        bootstrap_sims=bootstrap_sims,
        rng=rng,
    )
    if np.isnan(var_loss):
        var_loss = _gaussian_var(returns, horizon=horizon, conf=conf)

    if var_loss < 0:
        # Numerical jitter can produce slightly negative values; clamp to 0.
        var_loss = 0.0

    return float(var_loss)


def _historical_simulation_var(
    returns: Series,
    *,
    horizon: int,
    conf: float,
    bootstrap_sims: int,
    rng: np.random.Generator,
) -> float:
    if len(returns) < max(MIN_HS_SAMPLES, horizon) or bootstrap_sims == 0:
        return float("nan")

    sample = returns.to_numpy()
    sim_paths = rng.choice(sample, size=(bootstrap_sims, horizon), replace=True)
    aggregated = sim_paths.sum(axis=1)
    quantile = np.quantile(aggregated, 1 - conf)
    return float(max(0.0, -quantile))


def _gaussian_var(returns: Series, *, horizon: int, conf: float) -> float:
    mean = returns.mean()
    std = returns.std(ddof=1)
    if np.isnan(std) or std == 0:
        loss = -float(mean) * horizon
        return float(max(0.0, loss))

    normal = NormalDist(mu=float(mean), sigma=float(std))
    quantile = normal.inv_cdf(1 - conf)
    horizon_loss = -(mean * horizon + np.sqrt(horizon) * std * quantile)
    return float(max(0.0, horizon_loss))


__all__ = ["atr", "historical_var", "RiskComputationError", "ATRResult"]

