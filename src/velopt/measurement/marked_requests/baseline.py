"""The usual way: compare the totals."""

from __future__ import annotations


def totals_agree(accepted: int, calls: int, rows: int) -> bool:
    """As many calls and records as accepted requests. A doubled and a lost one cancel out."""
    return accepted == calls == rows
