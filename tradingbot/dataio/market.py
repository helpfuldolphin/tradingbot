from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, Optional

import pandas as pd
import requests
from pandas import DataFrame, Series
from requests import Response, Session
from requests.exceptions import RequestException

from tradingbot.utils.prices import compute_atr


class PolygonClientError(RuntimeError):
    """Base exception raised for Polygon market data failures."""


@dataclass(frozen=True)
class RetryConfig:
    max_attempts: int = 5
    backoff_factor: float = 0.5
    max_backoff: float = 8.0
    timeout: float = 10.0


class PolygonClient:
    """
    Lightweight client for Polygon.io market data APIs with resilient retry logic.
    """

    BASE_URL = "https://api.polygon.io"
    _RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}

    def __init__(
        self,
        api_key: Optional[str] = None,
        session: Optional[Session] = None,
        retry_config: Optional[RetryConfig] = None,
    ) -> None:
        self.api_key = api_key or os.getenv("POLYGON_API_KEY")
        if not self.api_key:
            raise PolygonClientError("POLYGON_API_KEY environment variable is required")

        self.session = session or requests.Session()
        self.retry_config = retry_config or RetryConfig()

    # --------------------------------------------------------------------- #
    # Public API
    # --------------------------------------------------------------------- #
    def get_daily_ohlc(
        self, symbol: str, start: date | str, end: date | str
    ) -> DataFrame:
        """
        Fetch daily OHLC aggregate bars for the provided date range.
        Returns a DataFrame with columns:
        timestamp (UTC), open, high, low, close, volume, vw
        """
        params = {
            "adjusted": "true",
            "sort": "asc",
            "limit": 50000,
        }
        start_str = self._normalize_date(start)
        end_str = self._normalize_date(end)
        path = f"/v2/aggs/ticker/{symbol.upper()}/range/1/day/{start_str}/{end_str}"
        payload = self._request(path, params=params)
        return self._parse_aggregate(payload)

    def get_intraday(self, symbol: str, target_date: date | str) -> DataFrame:
        """
        Fetch minute-level intraday bars for the given date.
        """
        params = {
            "adjusted": "true",
            "sort": "asc",
            "limit": 50000,
        }
        date_str = self._normalize_date(target_date)
        path = f"/v2/aggs/ticker/{symbol.upper()}/range/1/minute/{date_str}/{date_str}"
        payload = self._request(path, params=params)
        return self._parse_aggregate(payload)

    def get_atr(self, symbol: str, lookback: int = 14) -> float:
        """
        Compute the Average True Range using Polygon daily bars.
        """
        if lookback <= 0:
            raise PolygonClientError("lookback must be positive")

        end_date = datetime.utcnow().date()
        start_date = end_date - timedelta(days=lookback * 3)
        df = self.get_daily_ohlc(symbol, start_date, end_date)
        if df.empty or len(df) < lookback:
            raise PolygonClientError(
                f"Insufficient daily bars to compute ATR (have {len(df)}, need {lookback})"
            )
        atr_series = compute_atr(df, n=lookback).dropna()
        if atr_series.empty:
            raise PolygonClientError("ATR computation returned no values")
        return float(atr_series.iloc[-1])

    # --------------------------------------------------------------------- #
    # Internal helpers
    # --------------------------------------------------------------------- #
    def _request(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.BASE_URL}{path}"
        params = dict(params or {})
        params.setdefault("apiKey", self.api_key)
        attempt = 0
        delay = self.retry_config.backoff_factor

        while True:
            attempt += 1
            try:
                response = self.session.get(
                    url, params=params, timeout=self.retry_config.timeout
                )
            except RequestException as exc:
                if attempt >= self.retry_config.max_attempts:
                    raise PolygonClientError(f"Network error contacting Polygon: {exc}") from exc
                time.sleep(min(delay, self.retry_config.max_backoff))
                delay = min(delay * 2, self.retry_config.max_backoff)
                continue

            if response.status_code == 200:
                return self._validate_payload(response)

            if (
                response.status_code in self._RETRYABLE_STATUS
                and attempt < self.retry_config.max_attempts
            ):
                sleep_for = self._retry_after(response, delay)
                time.sleep(sleep_for)
                delay = min(delay * 2, self.retry_config.max_backoff)
                continue

            self._raise_error(response)

    def _validate_payload(self, response: Response) -> Dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise PolygonClientError("Invalid JSON response from Polygon") from exc

        if payload.get("status") == "ERROR":
            raise PolygonClientError(payload.get("error", "Polygon returned an error"))
        return payload

    def _retry_after(self, response: Response, default_delay: float) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return float(retry_after)
            except ValueError:
                pass
        return min(default_delay, self.retry_config.max_backoff)

    def _raise_error(self, response: Response) -> None:
        try:
            payload = response.json()
            message = payload.get("error") or payload.get("message")
        except ValueError:
            message = response.text or response.reason
        raise PolygonClientError(
            f"Polygon API request failed ({response.status_code}): {message}"
        )

    def _parse_aggregate(self, payload: Dict[str, Any]) -> DataFrame:
        results: Iterable[Dict[str, Any]] = payload.get("results") or []
        df = pd.DataFrame(results)
        if df.empty:
            return pd.DataFrame(
                columns=["timestamp", "open", "high", "low", "close", "volume", "vw"]
            )

        rename_map = {
            "t": "timestamp",
            "o": "open",
            "h": "high",
            "l": "low",
            "c": "close",
            "v": "volume",
            "vw": "vw",
        }
        df = df.rename(columns=rename_map)
        if "timestamp" in df:
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True).dt.tz_convert(
                None
            )
        columns = [col for col in ["timestamp", "open", "high", "low", "close", "volume", "vw"] if col in df]
        return df[columns]

    @staticmethod
    def _normalize_date(value: date | str) -> str:
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, str):
            return value
        raise PolygonClientError(f"Unsupported date value: {value!r}")


__all__ = ["PolygonClient", "PolygonClientError", "RetryConfig"]

