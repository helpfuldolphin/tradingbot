"""Tradingbot package."""

"""
Core package initialization for the tradingbot project.

Exposes high-level modules while keeping imports lightweight to avoid
side-effects during start-up and testing.
"""

__all__ = [
    "dataio",
    "signals",
]
"""Trading bot research and execution scaffold."""

from importlib import metadata


def __getattr__(name: str) -> str:
    if name == "__version__":
        try:
            return metadata.version("tradingbot")
        except metadata.PackageNotFoundError:  # pragma: no cover - dev environment
            return "0.0.0"
    raise AttributeError(name)


__all__ = ["__version__"]
"""Core package for the tradingbot application."""

__all__ = ["__version__"]
__version__ = "0.1.0"
