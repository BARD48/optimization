"""The usual way: the one figure that the group reports is what it needs."""

from __future__ import annotations


def memory_in_use(current: str) -> int:
    """The text of ``memory.current`` as a number of bytes."""
    return int(current.strip())


def nearly_full(current: str, limit: int, share: float = 0.9) -> bool:
    """The usual alarm: more than ``share`` of the limit is in use."""
    return memory_in_use(current) > share * limit
