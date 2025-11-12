"""Pre-mortem failure mode prioritization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence, Tuple


@dataclass(frozen=True)
class FailureModeTemplate:
    """Static description of a failure mode."""

    key: str
    description: str
    mitigation: str
    weight_regime: float = 1.0
    weight_margin: float = 1.0
    weight_beta: float = 1.0

    def weights(self) -> Tuple[float, float, float]:
        return self.weight_regime, self.weight_margin, self.weight_beta


def prioritize_pre_mortem(edge: str, context: Mapping[str, float]) -> List[Dict[str, object]]:
    """Generate the three most severe failure modes for the provided trading edge.

    Parameters
    ----------
    edge:
        Identifier for the trading edge (e.g. ``"AI_MICROCAP"`` or ``"WSB_REFLEX"``).
    context:
        Mapping that must at least contain ``regime_risk``, ``score``,
        ``score_threshold`` and ``symbol_beta``.

    Returns
    -------
    list of dict
        Three dictionaries sorted in deterministic order by descending severity.

    Raises
    ------
    ValueError
        If the edge type is unknown.
    """

    templates = _load_templates(edge)

    regime_component = _severity_from_regime(context.get("regime_risk"))
    margin_component = _severity_from_margin(
        context.get("score"), context.get("score_threshold")
    )
    beta_component = _severity_from_beta(context.get("symbol_beta"))

    scored: List[Dict[str, object]] = []
    for idx, template in enumerate(templates):
        severity = _combine_severity(
            template.weights(),
            regime_component,
            margin_component,
            beta_component,
        )
        scored.append(
            {
                "failure": template.description,
                "severity": severity,
                "mitigation": template.mitigation,
                "_order": idx,
            }
        )

    scored.sort(key=lambda item: (-item["severity"], item["_order"]))
    top_three = scored[:3]
    for item in top_three:
        item.pop("_order", None)
    return top_three


def _load_templates(edge: str) -> Sequence[FailureModeTemplate]:
    edge_normalized = edge.upper()
    if edge_normalized == "AI_MICROCAP":
        return (
            FailureModeTemplate(
                key="liquidity_vacuum",
                description="Liquidity evaporates and micro-cap fills blow through levels.",
                mitigation="Throttle exposure, pre-arrange dark pool liquidity, widen execution bands.",
                weight_regime=1.5,
                weight_margin=1.2,
                weight_beta=1.3,
            ),
            FailureModeTemplate(
                key="regime_flip",
                description="Market regime flips against small-cap growth factors.",
                mitigation="Hedge via short Russell micro-cap basket and pause new entries.",
                weight_regime=2.0,
                weight_margin=1.0,
                weight_beta=1.0,
            ),
            FailureModeTemplate(
                key="model_overfit",
                description="Model overfit signals collapse when score momentum stalls.",
                mitigation="Force retrain on rolling window and cap daily signal turnover.",
                weight_regime=1.0,
                weight_margin=1.8,
                weight_beta=0.8,
            ),
            FailureModeTemplate(
                key="news_shock",
                description="Single-name headline drives gap move on concentrated book.",
                mitigation="Install news sentiment alerting and shrink per-symbol allocation.",
                weight_regime=1.2,
                weight_margin=1.4,
                weight_beta=1.6,
            ),
        )
    if edge_normalized == "WSB_REFLEX":
        return (
            FailureModeTemplate(
                key="sentiment_snapback",
                description="Retail sentiment mean-reverts faster than signal decay.",
                mitigation="Tighten trailing stops and fade position size into strength.",
                weight_regime=1.4,
                weight_margin=1.2,
                weight_beta=1.0,
            ),
            FailureModeTemplate(
                key="brokerage_halts",
                description="Brokerage halts or reg-T limits lock positions during squeeze.",
                mitigation="Distribute orders across brokers and pre-size for halt risk.",
                weight_regime=1.0,
                weight_margin=1.6,
                weight_beta=1.4,
            ),
            FailureModeTemplate(
                key="gamma_snap",
                description="Dealer gamma hedging flips direction amplifying downside.",
                mitigation="Use options overlay to cap tail risk and stagger exits.",
                weight_regime=1.6,
                weight_margin=1.0,
                weight_beta=1.8,
            ),
            FailureModeTemplate(
                key="vol_crush",
                description="Implied vol crush erodes premium harvested by strategy.",
                mitigation="Rotate into delta-neutral structures and reduce size pre-earnings.",
                weight_regime=1.2,
                weight_margin=1.3,
                weight_beta=1.5,
            ),
        )
    raise ValueError(f"Unsupported edge '{edge}'.")


def _severity_from_regime(regime_risk: object) -> float:
    value = _coerce_to_float(regime_risk, default=0.0)
    value = max(0.0, min(1.0, value))
    return 1.0 + 4.0 * value


def _severity_from_margin(score: object, threshold: object) -> float:
    score_val = _coerce_to_float(score, default=None)
    threshold_val = _coerce_to_float(threshold, default=None)

    if score_val is None or threshold_val is None:
        return 3.0

    margin = score_val - threshold_val
    if margin <= 0:
        return 5.0
    if margin >= 6.0:
        return 1.0

    scale = margin / 6.0
    return 5.0 - 4.0 * scale


def _severity_from_beta(beta: object) -> float:
    beta_val = _coerce_to_float(beta, default=1.0)
    beta_clamped = max(0.0, min(beta_val, 3.0))

    adjusted = max(0.0, beta_clamped - 0.5) / 2.5
    return 1.0 + 4.0 * adjusted


def _combine_severity(
    weights: Tuple[float, float, float],
    regime_component: float,
    margin_component: float,
    beta_component: float,
) -> int:
    weight_sum = sum(weights)
    if weight_sum == 0:
        return 1
    raw = (
        weights[0] * regime_component
        + weights[1] * margin_component
        + weights[2] * beta_component
    ) / weight_sum
    clamped = max(1.0, min(5.0, raw))
    return int(round(clamped))


def _coerce_to_float(value: object, default: float | None = None) -> float | None:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


__all__ = ["prioritize_pre_mortem"]


