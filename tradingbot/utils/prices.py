from __future__ import annotations

import numpy as np
import pandas as pd
from pandas import DataFrame, Series


def compute_atr(df: DataFrame, n: int = 14) -> Series:
    """
    Compute the Average True Range (ATR) over a rolling window.

    Parameters
    ----------
    df : DataFrame
        Must contain 'high', 'low', and 'close' columns.
    n : int
        Window length for ATR calculation. Defaults to 14.

    Returns
    -------
    Series
        ATR values aligned with the input DataFrame index.
    """
    if n <= 0:
        raise ValueError("ATR period 'n' must be positive")

    required_cols = {"high", "low", "close"}
    missing_cols = required_cols - set(df.columns)
    if missing_cols:
        raise KeyError(f"DataFrame missing required columns: {missing_cols}")

    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)

    tr_components = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    )
    true_range = tr_components.max(axis=1, skipna=False)
    atr = true_range.rolling(window=n, min_periods=n).mean()
    return atr


def compute_returns(df: DataFrame) -> Series:
    """
    Compute simple returns from close prices.
    """
    if "close" not in df.columns:
        raise KeyError("DataFrame must contain a 'close' column")
    return df["close"].pct_change()


def rolling_vol(df: DataFrame, n: int = 20) -> Series:
    """
    Compute rolling volatility (standard deviation) of returns.
    """
    if n <= 1:
        raise ValueError("Rolling window 'n' must be greater than 1")

    returns = compute_returns(df).dropna()
    return returns.rolling(window=n, min_periods=n).std(ddof=0)


__all__ = ["compute_atr", "compute_returns", "rolling_vol"]

