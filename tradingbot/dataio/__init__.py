"""Data input and adapter interfaces."""

__all__ = []
"""
Data input/output helpers for the tradingbot project.

This package houses client integrations and adapters for upstream market data
providers.
"""

from .options import OratsClient

__all__ = ["OratsClient"]
"""Data ingestion modules for external data sources."""

from .wsb import AltIndexClient, ApeWisdomClient, persist_wsb_signals

__all__ = ["AltIndexClient", "ApeWisdomClient", "persist_wsb_signals"]
"""Data access layer for external market data providers."""

from .market import PolygonClient, PolygonClientError

__all__ = ["PolygonClient", "PolygonClientError"]

