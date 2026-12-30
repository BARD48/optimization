"""Jobs that write real files to a disk of which a part is pretended to be full."""

from __future__ import annotations

import errno
import os
import random
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from velopt.bench import Suite, Variant
from velopt.reliability.room_check import require_space
from velopt.reliability.room_check.baseline import write_and_hope

PIECE = bytes(64 * 1024)


@dataclass(frozen=True)
class Plan:
    """The size of each job and of its last run, in pieces, and the free space for each job."""

    sizes: list[tuple[int, int]]
    free: int


@dataclass(frozen=True)
class Outcome:
    results: list[str]
    wasted: int


class _Disk:
    """Passes writes on until the pretended space is used up."""

    def __init__(self, free: int) -> None:
        self.free = free

    def write(self, file: int, piece: bytes) -> int:
        if len(piece) > self.free:
            raise OSError(errno.ENOSPC, "no space left on device")
        self.free -= len(piece)
        return os.write(file, piece)


def _plan(jobs: int, free: int) -> Plan:
    """Two thirds of the jobs fit well, one third does not fit at all; sizes grow a little."""
    pick = random.Random(jobs)
    sizes = []
    for _ in range(jobs):
        share = pick.uniform(1.5, 3) if pick.random() < 1 / 3 else pick.uniform(0.1, 0.6)
        last = int(free * share)
        sizes.append((int(last * pick.uniform(1, 1.1)), last))
    return Plan(sizes, free)


def _pieces(count: int) -> Iterator[bytes]:
    return (PIECE for _ in range(count))


def _same_usage(usage: SimpleNamespace, path: object) -> SimpleNamespace:
    return usage


def _run(ask_first: bool) -> Callable[[Plan], Outcome]:
    def run(plan: Plan) -> Outcome:
        results, wasted = [], 0
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "result"
            for size, last in plan.sizes:
                disk = _Disk(plan.free * len(PIECE))
                before = disk.free
                try:
                    if ask_first:
                        last_size = last * len(PIECE)
                        free = SimpleNamespace(free=disk.free)
                        require_space(
                            path, last_size=last_size, floor=0, usage=partial(_same_usage, free)
                        )
                    write_and_hope(path, _pieces(size), disk.write)
                    results.append("done")
                except OSError as error:
                    if error.errno != errno.ENOSPC:
                        raise
                    results.append("no space")
                    wasted += before - disk.free
        return Outcome(results, wasted)

    return run


SUITE = Suite(
    technique="reliability.room_check",
    variants=(
        Variant("start and hope", _run(ask_first=False)),
        Variant("ask first", _run(ask_first=True)),
    ),
    datasets={
        "small": lambda: _plan(9, 16),
        "medium": lambda: _plan(16, 24),
        "large": lambda: _plan(24, 48),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"mib_written_for_nothing": round(outcome.wasted / 1024**2, 2)},
    notes="the jobs either fit well or not at all; near the limit asking first refuses some more",
)
