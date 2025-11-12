from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from click.testing import CliRunner

from tradingbot.cli.main import cli
from tradingbot.config import get_settings
from tradingbot.db.models import Base, Regime
from tradingbot.signals.regime import RegimeThresholds, latest_regime


@dataclass
class StaticRegimeDataSource:
    vix: float
    spy_pctile: float
    liquidity: float

    def vix_level(self) -> float:
        return self.vix

    def spy_options_vol_percentile(self) -> float:
        return self.spy_pctile

    def liquidity_score(self) -> float:
        return self.liquidity


@pytest.fixture()
def thresholds() -> RegimeThresholds:
    return RegimeThresholds(
        vix_caution=20.0,
        vix_red=30.0,
        spy_vol_caution=60.0,
        spy_vol_red=80.0,
        liquidity_caution=0.6,
        liquidity_red=0.4,
    )


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(
        bind=engine, future=True, autoflush=False, autocommit=False, expire_on_commit=False
    )
    try:
        yield TestingSession
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_latest_regime_green_snapshot(session_factory, thresholds):
    data_source = StaticRegimeDataSource(vix=18.0, spy_pctile=40.0, liquidity=0.8)
    with session_factory() as session:
        result = latest_regime(
            data_source=data_source,
            thresholds=thresholds,
            session=session,
        )
        session.commit()

        assert result["regime_flag"] is True
        assert result["liquidity_flag"] is True

        row = session.execute(select(Regime)).scalar_one()
        assert row.regime_label == "green"
        assert row.volatility_regime == "subdued"
        assert row.liquidity_env == "supportive"
        features = row.regime_features
        assert features["vix"] == pytest.approx(18.0)
        assert features["liquidity_flag"] is True
        assert features["regime_flag"] is True


def test_latest_regime_caution_on_vix_boundary(session_factory, thresholds):
    data_source = StaticRegimeDataSource(vix=20.0, spy_pctile=40.0, liquidity=0.75)
    with session_factory() as session:
        result = latest_regime(
            data_source=data_source,
            thresholds=thresholds,
            session=session,
        )
        session.commit()

        assert result["regime_flag"] is False
        assert result["liquidity_flag"] is True

        row = session.execute(select(Regime)).scalar_one()
        assert row.regime_label == "caution"
        features = row.regime_features
        assert features["vix_regime"] == "caution"
        assert features["spy_vol_regime"] == "green"


def test_latest_regime_red_when_spy_vol_exceeds_threshold(session_factory, thresholds):
    data_source = StaticRegimeDataSource(vix=22.0, spy_pctile=81.0, liquidity=0.7)
    with session_factory() as session:
        result = latest_regime(
            data_source=data_source,
            thresholds=thresholds,
            session=session,
        )
        session.commit()

        assert result["regime_flag"] is False
        row = session.execute(select(Regime)).scalar_one()
        assert row.regime_label == "red"
        features = row.regime_features
        assert features["spy_vol_regime"] == "red"
        assert features["liquidity_flag"] is True


def test_liquidity_flag_turns_red_below_floor(session_factory, thresholds):
    data_source = StaticRegimeDataSource(vix=18.0, spy_pctile=40.0, liquidity=0.3)
    with session_factory() as session:
        result = latest_regime(
            data_source=data_source,
            thresholds=thresholds,
            session=session,
        )
        session.commit()

        assert result["regime_flag"] is False
        assert result["liquidity_flag"] is False

        row = session.execute(select(Regime)).scalar_one()
        assert row.regime_label == "red"
        features = row.regime_features
        assert features["liquidity_regime"] == "red"


def _install_in_memory_session(engine):
    SessionLocal = sessionmaker(
        bind=engine,
        future=True,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    @contextmanager
    def _session_scope():
        session = SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return _session_scope


def test_cli_regime_snapshot_persists_row(monkeypatch):
    runner = CliRunner()
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    get_settings.cache_clear()
    monkeypatch.setenv("REGIME_VIX_LEVEL", "18.5")
    monkeypatch.setenv("REGIME_SPY_OPTIONS_VOL_PCTILE", "42.0")
    monkeypatch.setenv("REGIME_LIQUIDITY_SCORE", "0.7")
    session_scope = _install_in_memory_session(engine)
    monkeypatch.setattr("tradingbot.signals.regime.get_session", session_scope)
    result = runner.invoke(cli, ["regime-snapshot"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["regime_flag"] is True
    with session_scope() as session:
        row = session.execute(select(Regime)).scalar_one()
        assert row.regime_label == "green"
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_cli_respects_threshold_env(monkeypatch):
    runner = CliRunner()
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    get_settings.cache_clear()
    monkeypatch.setenv("REGIME_VIX_CAUTION", "10")
    monkeypatch.setenv("REGIME_VIX_RED", "15")
    monkeypatch.setenv("REGIME_SPY_OPTIONS_VOL_CAUTION", "50")
    monkeypatch.setenv("REGIME_SPY_OPTIONS_VOL_RED", "70")
    monkeypatch.setenv("REGIME_LIQUIDITY_CAUTION", "0.5")
    monkeypatch.setenv("REGIME_LIQUIDITY_RED", "0.25")
    monkeypatch.setenv("REGIME_VIX_LEVEL", "12.0")
    monkeypatch.setenv("REGIME_SPY_OPTIONS_VOL_PCTILE", "40.0")
    monkeypatch.setenv("REGIME_LIQUIDITY_SCORE", "0.8")
    session_scope = _install_in_memory_session(engine)
    monkeypatch.setattr("tradingbot.signals.regime.get_session", session_scope)
    result = runner.invoke(cli, ["regime-snapshot"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["regime_flag"] is False
    with session_scope() as session:
        row = session.execute(select(Regime)).scalar_one()
        assert row.regime_label == "caution"
        features = row.regime_features
        assert features["vix_regime"] == "caution"
    Base.metadata.drop_all(engine)
    engine.dispose()

