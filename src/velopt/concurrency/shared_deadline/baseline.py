"""The usual way: every step has a timeout of its own, and nobody adds them up."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

R = TypeVar("R")


def run_steps(steps: Iterable[Callable[[float], R]], step_timeout: float) -> list[R]:
    """Call the steps one after the other, each with the full ``step_timeout`` in seconds."""
    return [step(step_timeout) for step in steps]
