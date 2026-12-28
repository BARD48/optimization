"""The usual way: one number for the resident memory, and an alarm when it has grown."""

from __future__ import annotations


def resident(status: str) -> int:
    """Resident bytes from the text of ``/proc/<pid>/status``."""
    for line in status.splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) * 1024
    raise ValueError("no VmRSS line")


def looks_like_a_leak(before: str, after: str, allowed: int) -> bool:
    """True when resident memory grew by more than ``allowed`` bytes, whatever it consists of."""
    return resident(after) - resident(before) > allowed
