from __future__ import annotations

import pytest

from tradingbot.dataio.options import OratsClient
from tradingbot.signals.reflexivity_wsb import consume_options_diagnostics


class _DummyResponse:
    def __init__(self, payload):
        self.payload = payload
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self.payload


class _DummySession:
    def __init__(self, payloads):
        self.payloads = payloads

    def get(self, url, params=None, headers=None, timeout=None):
        for endpoint, payload in self.payloads.items():
            if url.endswith(endpoint):
                return _DummyResponse(payload)
        raise AssertionError(f"Unexpected URL: {url}")


def test_orats_client_iv_and_oi_parsing():
    session = _DummySession(
        {
            "diagnostics/iv-percentile-30d": {"ivPercentile30d": "72.5", "asOf": "2025-11-12"},
            "diagnostics/oi-change-24h": {"oiChange24h": "12345.6", "asOf": "2025-11-12"},
            "diagnostics/skew-metrics": {
                "riskReversal": "1.2",
                "callPutSkew": "0.85",
                "butterfly": "0.15",
            },
        }
    )
    client = OratsClient(session=session)

    iv_snapshot = client.iv_percentile_30d("GME")
    oi_snapshot = client.oi_change_24h("GME")
    skew_snapshot = client.skew_metrics("GME")

    assert iv_snapshot["iv_percentile_30d"] == pytest.approx(72.5)
    assert oi_snapshot["oi_change_24h"] == pytest.approx(12345.6)
    assert skew_snapshot["risk_reversal"] == pytest.approx(1.2)
    assert skew_snapshot["call_put_skew"] == pytest.approx(0.85)
    assert skew_snapshot["butterfly"] == pytest.approx(0.15)


class _FakeOratsClient:
    def __init__(self, iv_percentile: float | None, oi_change: float | None):
        self._iv_percentile = iv_percentile
        self._oi_change = oi_change

    def iv_percentile_30d(self, symbol: str):
        return {"symbol": symbol, "iv_percentile_30d": self._iv_percentile}

    def oi_change_24h(self, symbol: str):
        return {"symbol": symbol, "oi_change_24h": self._oi_change}

    def skew_metrics(self, symbol: str):
        return {"symbol": symbol, "risk_reversal": 0.0, "call_put_skew": 0.0, "butterfly": 0.0}


def test_consume_options_diagnostics_merges_scores():
    client = _FakeOratsClient(iv_percentile=82.5, oi_change=15000.0)
    result = consume_options_diagnostics("AMC", client=client)

    assert result["iv_percentile_30d"] == pytest.approx(82.5)
    assert result["oi_change_24h"] == pytest.approx(15000.0)
    assert 0.0 <= result["reflexivity_score"] <= 100.0
    assert result["reflexivity_score"] > result["iv_percentile_30d"]


def test_consume_options_diagnostics_handles_missing_values():
    client = _FakeOratsClient(iv_percentile=None, oi_change=None)
    result = consume_options_diagnostics("BBBY", client=client)

    assert result["iv_percentile_30d"] is None
    assert result["oi_change_24h"] is None
    assert result["reflexivity_score"] == pytest.approx(50.0)

