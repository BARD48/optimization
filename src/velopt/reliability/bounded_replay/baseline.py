"""The usual way: load everything that is missing, apply it, and remember the end."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

from velopt.reliability.bounded_replay.optimized import Checkpoint, ReplayReport

T = TypeVar("T")


def replay_all(
    read: Callable[[int, int], Sequence[tuple[int, T]]],
    apply: Callable[[list[T]], object],
    checkpoint: Checkpoint,
) -> ReplayReport:
    """One block as large as the backlog. If the process ends early, all of it starts again."""
    position = checkpoint.load()
    backlog = read(position, 2**63 - 1)
    if not backlog:
        return ReplayReport(0, 0, 0, position)
    apply([entry for _, entry in backlog])
    position = backlog[-1][0]
    checkpoint.save(position)
    return ReplayReport(len(backlog), 1, len(backlog), position)
