"""Scan inline markup in linear time by remembering where the next closer is."""

from velopt.serialization.remembered_closer.optimized import (
    DEFAULT_PAIRS,
    Cursor,
    Pair,
    Span,
    scan_markup,
)

__all__ = ["DEFAULT_PAIRS", "Cursor", "Pair", "Span", "scan_markup"]
