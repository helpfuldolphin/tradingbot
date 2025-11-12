from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Optional, Sequence

import pandas as pd
import requests

logger = logging.getLogger(__name__)

try:  # pragma: no cover - typing-only import when mypy available
    from typing import Protocol
except ImportError:  # pragma: no cover - Python <3.8 fallback
    Protocol = object  # type: ignore[misc, assignment]


WSB_COLUMNS: Sequence[str] = ("ts", "symbol", "mentions", "upvotes", "comments")


def _coerce_timestamp(value: Any) -> pd.Timestamp:
    if value is None or value == "":
        return pd.Timestamp.now(tz="UTC")
    if isinstance(value, (int, float)):
        return pd.to_datetime(value, unit="s", utc=True)
    try:
        ts = pd.to_datetime(value, utc=True)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        return ts
    except (TypeError, ValueError) as exc:  # pragma: no cover - defensive path
        logger.debug("Falling back to UTC now for timestamp %s (%s)", value, exc)
        return pd.Timestamp.now(tz="UTC")


def _coerce_int(row: Dict[str, Any], keys: Sequence[str], default: int = 0) -> int:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            try:
                return int(float(row[key]))
            except (TypeError, ValueError):
                logger.debug("Failed to coerce %s=%s to int", key, row[key])
    return default


@dataclass(slots=True)
class BaseWSBClient:
    """Base client for WallStreetBets data providers."""

    session: requests.Session | None = None
    timeout: int = 10

    def __post_init__(self) -> None:
        if self.session is None:
            self.session = requests.Session()

    def fetch_recent_mentions(self) -> pd.DataFrame:
        raise NotImplementedError

    def _normalize(  # noqa: PLR0913 - clarity matters more than argument count here
        self,
        rows: Iterable[Dict[str, Any]],
        *,
        default_ts: Optional[Any] = None,
        symbol_key_candidates: Sequence[str] = ("ticker", "symbol"),
    ) -> pd.DataFrame:
        rows_list = list(rows)
        records = []
        default_timestamp = _coerce_timestamp(default_ts)
        for row in rows_list:
            symbol: Optional[str] = None
            for key in symbol_key_candidates:
                if key in row and row[key]:
                    symbol = str(row[key]).upper().strip()
                    break
            if not symbol:
                continue
            row_ts = _coerce_timestamp(
                row.get("timestamp")
                or row.get("created_at")
                or row.get("updated_at")
                or row.get("last_update")
                or default_timestamp
            )
            record = {
                "ts": row_ts,
                "symbol": symbol,
                "mentions": _coerce_int(
                    row, ("mentions", "mention_count", "mentions_24h", "mentions_today")
                ),
                "upvotes": _coerce_int(row, ("upvotes", "upvotes_24h", "score", "upvote")),
                "comments": _coerce_int(
                    row, ("comments", "comment_count", "comments_24h", "replies")
                ),
            }
            records.append(record)

        frame = pd.DataFrame.from_records(records, columns=WSB_COLUMNS)
        if not frame.empty:
            frame = frame.sort_values(by=["symbol", "ts"]).reset_index(drop=True)
        frame.attrs["raw_payload"] = rows_list
        return frame


class ApeWisdomClient(BaseWSBClient):
    """Client for the apewisdom.io API."""

    base_url: str = "https://apewisdom.io/api/v1.0"
    resource: str = "filter/all-stocks/page/1"

    def fetch_recent_mentions(self) -> pd.DataFrame:
        url = f"{self.base_url}/{self.resource}"
        logger.debug("Requesting ApeWisdom data from %s", url)
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        payload: Dict[str, Any] = response.json()
        data = payload.get("data", [])
        updated_at = payload.get("last_update") or payload.get("updated_at")
        return self._normalize(data, default_ts=updated_at)


class AltIndexClient(BaseWSBClient):
    """Client for the alternative.me (AltIndex) WallStreetBets endpoint."""

    base_url: str = "https://api.alternative.me/v1"
    resource: str = "social/volume"
    platform: str = "wallstreetbets"

    def fetch_recent_mentions(self) -> pd.DataFrame:
        params = {"platform": self.platform}
        url = f"{self.base_url}/{self.resource}/"
        logger.debug("Requesting AltIndex data from %s with params %s", url, params)
        response = self.session.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        payload: Dict[str, Any] = response.json()
        series = payload.get("data", [])
        default_ts = payload.get("timestamp") or payload.get("updated_at")
        normalized = self._normalize(
            series,
            default_ts=default_ts,
            symbol_key_candidates=("ticker", "symbol", "name"),
        )
        if not normalized.empty:
            normalized["symbol"] = normalized["symbol"].str.replace(r"[^A-Z]", "", regex=True)
        return normalized


def persist_wsb_signals(
    df: pd.DataFrame,
    db_session: "SessionProtocol",
    *,
    sentiment_key: str = "velocity_z",
    score_key: str = "reflexivity_score",
) -> None:
    """Persist WallStreetBets signals into the database."""
    from tradingbot.db.models import WSBSignal  # Local import to avoid circular deps

    if df.empty:
        logger.info("No WSB signals to persist.")
        return

    missing = [column for column in WSB_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"DataFrame missing required columns: {missing}")

    df = df.copy()
    if sentiment_key not in df.columns:
        df[sentiment_key] = pd.NA
    if score_key not in df.columns:
        df[score_key] = pd.NA

    raw_payload = df.attrs.get("raw_payload")
    raw_payload_map: Dict[str, Any] = {}
    if isinstance(raw_payload, list):
        for row in raw_payload:
            symbol = (row.get("ticker") or row.get("symbol") or "").upper()
            if symbol:
                raw_payload_map[symbol] = row

    for record in df.to_dict(orient="records"):
        payload = _jsonify_payload(raw_payload_map.get(record["symbol"], record))
        db_session.merge(
            WSBSignal(
                signal_id=WSBSignal.build_id(record["symbol"], record["ts"]),
                captured_at=_coerce_timestamp(record["ts"]).tz_localize(None),
                symbol=record["symbol"],
                mention_count=int(record.get("mentions") or 0),
                sentiment_score=(
                    float(record.get(sentiment_key)) if record.get(sentiment_key) is not pd.NA else None
                ),
                buzz_rank=(
                    float(record.get(score_key)) if record.get(score_key) is not pd.NA else None
                ),
                raw_payload=payload,
            )
        )
    db_session.commit()


class SessionProtocol(Protocol):
    """Protocol describing the minimal methods required from a DB session."""

    def merge(self, instance: Any) -> Any:
        ...

    def commit(self) -> None:
        ...


def _jsonify_payload(payload: Any) -> Any:
    if isinstance(payload, dict):
        return {str(key): _jsonify_payload(value) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_jsonify_payload(item) for item in payload]
    if isinstance(payload, pd.Timestamp):
        ts = payload
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
        return ts.isoformat()
    if hasattr(payload, "isoformat"):
        try:
            return payload.isoformat()
        except Exception:  # pragma: no cover - defensive
            return str(payload)
    if isinstance(payload, (pd.Series, pd.Index)):  # pragma: no branch - direct conversion
        return payload.tolist()
    return payload

