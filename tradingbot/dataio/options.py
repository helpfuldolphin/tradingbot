from __future__ import annotations

import math
import os
from typing import Any, Dict, Optional, Sequence, Tuple

try:  # pragma: no cover - optional dependency
    import requests
except ImportError:  # pragma: no cover - optional dependency
    requests = None  # type: ignore[assignment]

from tradingbot.utils.logging import logger


class OratsClient:
    """
    Lightweight client for extracting diagnostic option metrics from the ORATS API.

    The methods focus on high-signal metrics that the trading system consumes.
    They intentionally return dictionaries for ergonomic merging with other data
    sources and are defensive against missing data to keep the signal pipeline
    resilient.
    """

    DEFAULT_BASE_URL = "https://api.orats.com"

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        session: Optional[Any] = None,
        timeout: float = 10.0,
    ) -> None:
        self.api_key = api_key or os.getenv("ORATS_API_KEY")
        self.base_url = (base_url or os.getenv("ORATS_BASE_URL", self.DEFAULT_BASE_URL)).rstrip("/")
        self.timeout = timeout
        self._session = session or self._build_default_session()

    # --------------------------------------------------------------------- #
    # Public diagnostics
    # --------------------------------------------------------------------- #
    def iv_percentile_30d(self, symbol: str) -> Dict[str, Any]:
        """
        Fetch the 30-day implied volatility percentile snapshot for ``symbol``.

        Returns a dictionary with the following keys:
        - ``symbol``: The ticker used for the request.
        - ``iv_percentile_30d``: Percentile value in [0, 100] or ``None``.
        - ``as_of``: ISO 8601 timestamp associated with the measurement, if provided.
        """
        payload = self._request("diagnostics/iv-percentile-30d", {"symbol": symbol})
        entry = self._single_record(payload)
        snapshot = {
            "symbol": symbol,
            "iv_percentile_30d": self._coalesce(
                entry, ("iv_percentile_30d", "ivPercentile30d", "iv_percentile")
            ),
            "as_of": self._coalesce(entry, ("as_of", "asOf", "date")),
        }
        snapshot["iv_percentile_30d"] = self._to_float(snapshot.get("iv_percentile_30d"))
        return snapshot

    def oi_change_24h(self, symbol: str) -> Dict[str, Any]:
        """
        Fetch the 24 hour open-interest delta for ``symbol``.

        Returns a dictionary with:
        - ``symbol``: The ticker used for the request.
        - ``oi_change_24h``: Numeric change in open-interest or ``None``.
        - ``as_of``: ISO 8601 timestamp if supplied by the API.
        """
        payload = self._request("diagnostics/oi-change-24h", {"symbol": symbol})
        entry = self._single_record(payload)
        snapshot = {
            "symbol": symbol,
            "oi_change_24h": self._coalesce(
                entry, ("oi_change_24h", "oiChange24h", "openInterestChange")
            ),
            "as_of": self._coalesce(entry, ("as_of", "asOf", "date")),
        }
        snapshot["oi_change_24h"] = self._to_float(snapshot.get("oi_change_24h"))
        return snapshot

    def skew_metrics(self, symbol: str) -> Dict[str, Any]:
        """
        Fetch skew-oriented diagnostics such as risk-reversal and butterfly for ``symbol``.

        Returns a dictionary with:
        - ``symbol``: The ticker used for the request.
        - ``risk_reversal``: Difference between OTM call and put implied vols.
        - ``call_put_skew``: Ratio of call to put implied vol or ``None`` if unavailable.
        - ``butterfly``: Smile curvature metric if supplied.
        - ``as_of``: ISO 8601 timestamp if provided.
        """
        payload = self._request("diagnostics/skew-metrics", {"symbol": symbol})
        entry = self._single_record(payload)
        snapshot = {
            "symbol": symbol,
            "risk_reversal": self._coalesce(entry, ("risk_reversal", "riskReversal", "rr")),
            "call_put_skew": self._coalesce(entry, ("call_put_skew", "callPutSkew", "callOverPut")),
            "butterfly": self._coalesce(entry, ("butterfly", "bf", "butterfly_skew")),
            "as_of": self._coalesce(entry, ("as_of", "asOf", "date")),
        }
        for key in ("risk_reversal", "call_put_skew", "butterfly"):
            snapshot[key] = self._to_float(snapshot.get(key))
        return snapshot

    # --------------------------------------------------------------------- #
    # Internals
    # --------------------------------------------------------------------- #
    def _build_default_session(self) -> Any:
        if session := getattr(self, "_session", None):
            return session
        if requests is None:  # pragma: no cover - executed when requests is missing
            raise RuntimeError(
                "requests is not installed; provide a custom session when instantiating OratsClient."
            )
        return requests.Session()

    def _headers(self) -> Dict[str, str]:
        headers: Dict[str, str] = {
            "Accept": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _request(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Any:
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        try:
            response = self._session.get(  # type: ignore[call-arg]
                url,
                params=params,
                headers=self._headers(),
                timeout=self.timeout,
            )
        except Exception as exc:  # pragma: no cover - network/transport errors
            logger.warning("ORATS request failed for {endpoint}: {exc}", endpoint=endpoint, exc=exc)
            return None

        if hasattr(response, "raise_for_status"):
            try:
                response.raise_for_status()
            except Exception as exc:  # pragma: no cover - network errors
                logger.warning(
                    "ORATS responded with error for {endpoint}: {exc}", endpoint=endpoint, exc=exc
                )
                return None
        else:
            status_code = getattr(response, "status_code", None)
            if isinstance(status_code, int) and status_code >= 400:
                logger.warning(
                    "ORATS returned status {status} for {endpoint}",
                    status=status_code,
                    endpoint=endpoint,
                )
                return None

        try:
            return response.json()
        except Exception as exc:  # pragma: no cover - JSON decoding issues
            logger.warning(
                "ORATS response was not JSON for {endpoint}: {exc}", endpoint=endpoint, exc=exc
            )
            return None

    @staticmethod
    def _single_record(payload: Any) -> Dict[str, Any]:
        """
        Reduce various payload shapes (dict, list, nested dicts) down to a single dict.
        """
        if payload is None:
            return {}
        if isinstance(payload, dict):
            for key in ("data", "result", "results", "items"):
                nested = payload.get(key)
                if isinstance(nested, list):
                    return nested[0] if nested else {}
                if isinstance(nested, dict):
                    return nested
            return payload
        if isinstance(payload, list):
            return payload[0] if payload else {}
        return {}

    @staticmethod
    def _coalesce(mapping: Optional[Dict[str, Any]], keys: Sequence[str], default: Any = None) -> Any:
        if not isinstance(mapping, dict):
            return default
        for key in keys:
            if key in mapping and mapping[key] is not None:
                return mapping[key]
        return default

    @staticmethod
    def _to_float(value: Any) -> Optional[float]:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                return None
        return None


__all__ = ["OratsClient"]

