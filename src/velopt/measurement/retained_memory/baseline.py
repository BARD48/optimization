"""The usual way: resident memory before and after, and every rise is called a leak."""

from __future__ import annotations


def looks_like_a_leak(before: int | None, after: int | None, *, tolerance: int = 8 * 2**20) -> bool:
    """Has resident memory grown by more than ``tolerance`` bytes?"""
    return before is not None and after is not None and after - before > tolerance
