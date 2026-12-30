"""The usual way: each step works on a fresh copy, so that nothing is changed by surprise."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from velopt.memory.in_place_edits.optimized import Step, Table


def apply_edits(table: Sequence[Sequence[Any]], steps: Iterable[Step]) -> Table:
    current = [list(row) for row in table]
    for step in steps:
        current = [list(row) for row in current]
        step(current)
    return current
