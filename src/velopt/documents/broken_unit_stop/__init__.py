"""Judge structured text while it is generated, and stop at the first broken unit."""

from velopt.documents.broken_unit_stop.optimized import (
    Broken,
    BrokenUnitGuard,
    JudgedText,
    Limits,
    Markers,
    limits_from,
    read_until_broken,
)

__all__ = [
    "Broken",
    "BrokenUnitGuard",
    "JudgedText",
    "Limits",
    "Markers",
    "limits_from",
    "read_until_broken",
]
