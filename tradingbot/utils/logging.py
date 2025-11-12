"""Logging utilities built around Loguru."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from loguru import logger


def configure_logging(*, level: str = "INFO", serialize: bool = False, log_dir: Path | None = None) -> None:
    """Initialise Loguru with sensible defaults for the project."""

    logger.remove()

    sink: Any = sys.stdout
    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        sink = log_dir / "tradingbot.log"

    logger.add(
        sink,
        level=level,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level:<8} | {name}:{function}:{line} - {message}",
        enqueue=True,
        backtrace=True,
        diagnose=True,
        serialize=serialize,
    )

__all__ = ["configure_logging", "logger"]
