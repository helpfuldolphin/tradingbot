"""Portfolio synthesis modules."""

__all__ = []
"""Synthesis orchestration utilities for candidate generation."""

from .cot import generate_synthesis_cot
from .tickets import build_candidates

__all__ = ["generate_synthesis_cot", "build_candidates"]
"""Synthesis utilities."""


