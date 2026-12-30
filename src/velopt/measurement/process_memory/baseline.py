"""The usual way: add up the resident memory (RSS) of every process of the group."""

from __future__ import annotations

from collections.abc import Iterable


def resident(status: str) -> int:
    """RSS in bytes from the text of ``/proc/<pid>/status``, and 0 when the line is missing."""
    for line in status.splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    return 0


def total(processes: Iterable[str]) -> int:
    """Memory of a group: every page that three processes share is counted three times."""
    return sum(resident(status) for status in processes)
