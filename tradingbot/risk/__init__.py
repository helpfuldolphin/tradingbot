"""Risk management primitives."""

from .sizing import RiskSizingResult, size_position

__all__ = ["RiskSizingResult", "size_position"]
"""Risk management modules."""

__all__ = []
"""
Risk management utilities for sizing positions and monitoring portfolio exposure.

This package exposes two submodules:

* ``atr_var`` – volatility estimators (Average True Range and Value-at-Risk)
* ``sizing`` – position sizing helpers with strict per-trade risk caps
"""

from .atr_var import atr, historical_var
from .sizing import portfolio_var_guard, size_by_risk_cap

__all__ = [
    "atr",
    "historical_var",
    "size_by_risk_cap",
    "portfolio_var_guard",
]

