"""The usual way: measure one request on a quiet machine, add it to the base, call it a limit."""

from __future__ import annotations


def container_budget(
    fixed_bytes: int, worker_bytes: int, peak_workers: int, *, headroom: float = 0.0
) -> int:
    """The same arguments; how many workers run at once is not looked at."""
    return fixed_bytes + worker_bytes
