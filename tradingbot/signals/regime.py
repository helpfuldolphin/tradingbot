"""
Market regime classification backed by configurable thresholds and DB persistence.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Mapping, Optional, Protocol
from uuid import uuid4

from sqlalchemy.orm import Session

from tradingbot.config import Settings, get_settings
from tradingbot.db.models import Regime
from tradingbot.db.session import get_session

SEVERITY_ORDER = {"green": 0, "caution": 1, "red": 2}
CONFIDENCE_BY_LABEL = {"green": 0.9, "caution": 0.6, "red": 0.3}
VOL_ENV_BY_LABEL = {"green": "subdued", "caution": "elevated", "red": "stressed"}
LIQ_ENV_BY_LABEL = {"green": "supportive", "caution": "mixed", "red": "stressed"}


class RegimeDataSource(Protocol):
    """Interface for providing the latest macro/volatility metrics."""

    def vix_level(self) -> float:
        """Return the latest CBOE VIX level."""

    def spy_options_vol_percentile(self) -> float:
        """Return SPY options volatility percentile (0-100)."""

    def liquidity_score(self) -> float:
        """Return a unitless liquidity score where higher is better."""


@dataclass(frozen=True)
class RegimeThresholds:
    """Thresholds for mapping raw indicators into qualitative regimes."""

    vix_caution: float
    vix_red: float
    spy_vol_caution: float
    spy_vol_red: float
    liquidity_caution: float
    liquidity_red: float

    @classmethod
    def from_settings(cls, settings: Settings) -> "RegimeThresholds":
        return cls(
            vix_caution=settings.regime_vix_caution,
            vix_red=settings.regime_vix_red,
            spy_vol_caution=settings.regime_spy_vol_caution,
            spy_vol_red=settings.regime_spy_vol_red,
            liquidity_caution=settings.regime_liquidity_caution,
            liquidity_red=settings.regime_liquidity_red,
        )


class EnvironmentRegimeDataSource:
    """
    Default data source that reads input metrics from environment variables.

    Expected environment variables:
        REGIME_VIX_LEVEL
        REGIME_SPY_OPTIONS_VOL_PCTILE
        REGIME_LIQUIDITY_SCORE
    """

    _ENV_KEYS = {
        "vix": "REGIME_VIX_LEVEL",
        "spy_vol": "REGIME_SPY_OPTIONS_VOL_PCTILE",
        "liquidity": "REGIME_LIQUIDITY_SCORE",
    }

    def __init__(self, env: Optional[Mapping[str, str]] = None) -> None:
        self._env: Mapping[str, str] = env or os.environ

    def _read_float(self, key: str) -> float:
        raw_value = self._env.get(key)
        if raw_value is None:
            raise RuntimeError(
                f"Missing environment variable required for regime computation: {key}"
            )
        try:
            return float(raw_value)
        except ValueError as exc:  # pragma: no cover - defensive
            raise RuntimeError(
                f"Environment variable {key} must be numeric (got {raw_value!r})"
            ) from exc

    def vix_level(self) -> float:
        return self._read_float(self._ENV_KEYS["vix"])

    def spy_options_vol_percentile(self) -> float:
        return self._read_float(self._ENV_KEYS["spy_vol"])

    def liquidity_score(self) -> float:
        return self._read_float(self._ENV_KEYS["liquidity"])


def _classify_low_is_bad(value: float, caution: float, red: float) -> str:
    if value < caution:
        return "green"
    if value < red:
        return "caution"
    return "red"


def _classify_high_is_good(value: float, caution: float, red: float) -> str:
    if value >= caution:
        return "green"
    if value >= red:
        return "caution"
    return "red"


def _max_label(labels: tuple[str, ...]) -> str:
    return max(labels, key=lambda label: SEVERITY_ORDER[label])


def _persist_regime(
    *,
    session: Session,
    as_of: datetime,
    overall_label: str,
    vix_label: str,
    spy_label: str,
    liquidity_label: str,
    volatility_label: str,
    vix: float,
    spy_options_vol_pctile: float,
    liquidity_score: float,
    liquidity_flag: bool,
    regime_flag: bool,
) -> None:
    regime = Regime(
        regime_id=str(uuid4()),
        as_of=as_of,
        regime_label=overall_label,
        macro_theme=None,
        volatility_regime=VOL_ENV_BY_LABEL[volatility_label],
        liquidity_env=LIQ_ENV_BY_LABEL[liquidity_label],
        confidence=CONFIDENCE_BY_LABEL[overall_label],
        regime_features={
            "as_of": as_of.isoformat(),
            "vix": float(vix),
            "vix_regime": vix_label,
            "spy_options_vol_pctile": float(spy_options_vol_pctile),
            "spy_vol_regime": spy_label,
            "volatility_regime": volatility_label,
            "liquidity_score": float(liquidity_score),
            "liquidity_regime": liquidity_label,
            "liquidity_flag": bool(liquidity_flag),
            "regime_flag": bool(regime_flag),
            "regime_label": overall_label,
        },
        notes=None,
    )
    session.add(regime)
    session.flush()


def latest_regime(
    *,
    data_source: Optional[RegimeDataSource] = None,
    thresholds: Optional[RegimeThresholds] = None,
    session: Optional[Session] = None,
) -> Dict[str, object]:
    """
    Compute the latest regime flags and persist a snapshot to the database.

    Parameters
    ----------
    data_source:
        Optional custom data source for market inputs. Defaults to
        ``EnvironmentRegimeDataSource``.
    thresholds:
        Optional override for regime thresholds. Defaults to settings-configured
        thresholds.
    session:
        Optional SQLAlchemy session. If omitted, a managed session derived from
        :func:`tradingbot.db.session.get_session` is used.
    """

    settings_thresholds = thresholds or RegimeThresholds.from_settings(get_settings())
    source = data_source or EnvironmentRegimeDataSource()

    vix = float(source.vix_level())
    spy_pct = float(source.spy_options_vol_percentile())
    liquidity_score = float(source.liquidity_score())

    vix_label = _classify_low_is_bad(
        vix, settings_thresholds.vix_caution, settings_thresholds.vix_red
    )
    spy_label = _classify_low_is_bad(
        spy_pct, settings_thresholds.spy_vol_caution, settings_thresholds.spy_vol_red
    )
    liquidity_label = _classify_high_is_good(
        liquidity_score,
        settings_thresholds.liquidity_caution,
        settings_thresholds.liquidity_red,
    )

    overall_label = _max_label((vix_label, spy_label, liquidity_label))
    volatility_label = _max_label((vix_label, spy_label))
    liquidity_flag = liquidity_label != "red"
    regime_flag = overall_label == "green"

    as_of = datetime.now(timezone.utc)

    if session is None:
        with get_session() as managed_session:
            _persist_regime(
                session=managed_session,
                as_of=as_of,
                overall_label=overall_label,
                vix_label=vix_label,
                spy_label=spy_label,
                liquidity_label=liquidity_label,
                volatility_label=volatility_label,
                vix=vix,
                spy_options_vol_pctile=spy_pct,
                liquidity_score=liquidity_score,
                liquidity_flag=liquidity_flag,
                regime_flag=regime_flag,
            )
    else:
        _persist_regime(
            session=session,
            as_of=as_of,
            overall_label=overall_label,
            vix_label=vix_label,
            spy_label=spy_label,
            liquidity_label=liquidity_label,
            volatility_label=volatility_label,
            vix=vix,
            spy_options_vol_pctile=spy_pct,
            liquidity_score=liquidity_score,
            liquidity_flag=liquidity_flag,
            regime_flag=regime_flag,
        )

    return {
        "vix": vix,
        "spy_options_vol_pctile": spy_pct,
        "liquidity_flag": liquidity_flag,
        "regime_flag": regime_flag,
    }


__all__ = [
    "RegimeThresholds",
    "RegimeDataSource",
    "EnvironmentRegimeDataSource",
    "latest_regime",
]

