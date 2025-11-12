"""Signal generation modules."""

__all__ = []
"""
Signal generation utilities for tradingbot.

Currently exposes the reflexivity-driven WallStreetBets signal workflow.
"""

from .reflexivity_wsb import consume_options_diagnostics

__all__ = ["consume_options_diagnostics"]

