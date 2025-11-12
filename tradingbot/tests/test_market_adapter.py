from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pandas as pd
import pytest

from tradingbot.dataio.market import PolygonClient
from tradingbot.utils.prices import compute_atr


FIXTURE_DIR = Path(__file__).parent / "fixtures" / "polygon"


def _load_fixture(name: str) -> pd.DataFrame:
    path = FIXTURE_DIR / name
    df = pd.read_csv(path)
    return df


def _convert_payload(df: pd.DataFrame) -> Dict[str, Any]:
    return {
        "status": "OK",
        "results": df.to_dict(orient="records"),
    }


def _client(monkeypatch: pytest.MonkeyPatch, payload: Dict[str, Any]) -> PolygonClient:
    client = PolygonClient(api_key="test-key")
    monkeypatch.setattr(client, "_request", lambda *args, **kwargs: payload)
    return client


def test_get_daily_ohlc_returns_parsed_dataframe(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _load_fixture("daily_ohlc.csv")
    client = _client(monkeypatch, _convert_payload(raw))

    result = client.get_daily_ohlc("AAPL", "2023-01-01", "2023-01-03")

    assert list(result.columns) == [
        "timestamp",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "vw",
    ]
    assert len(result) == len(raw)
    assert pd.api.types.is_datetime64_ns_dtype(result["timestamp"])
    assert result["open"].iloc[0] == pytest.approx(raw.iloc[0]["o"])
    diffs = result["timestamp"].diff().dropna()
    assert (diffs > pd.Timedelta(0)).all()


def test_get_intraday_returns_minute_bars(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _load_fixture("intraday_minute.csv")
    client = _client(monkeypatch, _convert_payload(raw))

    result = client.get_intraday("AAPL", "2023-01-02")

    assert len(result) == len(raw)
    assert result["timestamp"].diff().dropna().eq(pd.Timedelta(minutes=1)).all()
    assert result["close"].iloc[-1] == pytest.approx(raw.iloc[-1]["c"])


def test_compute_atr_from_daily_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _load_fixture("daily_ohlc.csv")
    client = _client(monkeypatch, _convert_payload(raw))
    df = client.get_daily_ohlc("AAPL", "2023-01-01", "2023-01-03")

    atr = compute_atr(df, n=14).dropna()

    assert not atr.empty
    assert (atr > 0).all()
    assert atr.index.equals(df.index[-len(atr) :])


def test_polygon_client_get_atr(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _load_fixture("daily_ohlc.csv")
    payload = _convert_payload(raw)
    client = _client(monkeypatch, payload)
    df = client.get_daily_ohlc("AAPL", "2023-01-01", "2023-01-03")
    atr_value = client.get_atr("AAPL", lookback=2)

    assert atr_value > 0
    atr_series = compute_atr(df, n=14).dropna()
    assert atr_value == pytest.approx(float(atr_series.iloc[-1]))


def test_atr_smoke_monotonicity(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _load_fixture("daily_ohlc.csv")
    payload = _convert_payload(raw)
    client = _client(monkeypatch, payload)
    df = client.get_daily_ohlc("AAPL", "2023-01-01", "2023-01-03")

    atr_series = compute_atr(df, n=14).dropna()

    assert not atr_series.isna().any()
    assert not atr_series.is_monotonic_increasing
    assert not atr_series.is_monotonic_decreasing

