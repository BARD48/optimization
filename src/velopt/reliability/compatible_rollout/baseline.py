"""The usual way: start, and find out from the first statement that does not fit."""

from __future__ import annotations

from collections.abc import Callable, Iterable


def run_steps(steps: Iterable[Callable[[], object]]) -> None:
    """Run the steps of a request in order. An error leaves the earlier ones done."""
    for step in steps:
        step()
