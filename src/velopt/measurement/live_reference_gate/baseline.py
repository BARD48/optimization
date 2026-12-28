"""The usual way: a floor that was measured once and written into the build file."""

from __future__ import annotations

from collections.abc import Callable
from statistics import fmean


def gate_against_floor(candidate: Callable[[], float], *, floor: float, rounds: int = 12) -> str:
    """``pass`` if the candidate's mean score reaches the floor, else ``fail``."""
    return "pass" if fmean(candidate() for _ in range(rounds)) >= floor else "fail"
