"""Go on behind the last sound result instead of starting again.

A run over many units, such as the pages of a document, can go wrong at some point: from there on
the output repeats itself, stops, or belongs to other pages. What came before is fine. Checking the
results one by one shows where the trouble began, and the next run starts there.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from typing import Generic, TypeVar

U = TypeVar("U")
R = TypeVar("R")


@dataclass(frozen=True)
class ResumedRun(Generic[R]):
    """What became of each unit. Every index is in exactly one of ``done``, ``failed``, ``rest``."""

    done: dict[int, R]  #: the checked results, in order
    failed: dict[int, Exception | None]  #: units that fail even alone, and the error if there was
    rest: range  #: units behind the last run that was allowed
    runs: int
    units_sent: int
    error: Exception | None  #: the last error of ``process``

    @property
    def complete(self) -> bool:
        return not self.failed and not self.rest


def _each(
    process: Callable[[Sequence[U]], Iterable[R]], region: Sequence[U]
) -> Generator[R, None, None]:
    yield from process(region)


def _sound_part(
    region: Sequence[U],
    process: Callable[[Sequence[U]], Iterable[R]],
    check: Callable[[U, R], bool],
) -> tuple[list[R], Exception | None]:
    """The results up to the first one that is wrong or missing."""
    sound: list[R] = []
    with closing(_each(process, region)) as results:  # ends a generator that is not read further
        for unit in region:
            try:
                result = next(results)
            except StopIteration:
                break
            except Exception as error:
                return sound, error
            if not check(unit, result):
                break
            sound.append(result)
    return sound, None


def process_with_remainder(
    units: Sequence[U],
    process: Callable[[Sequence[U]], Iterable[R]],
    check: Callable[[U, R], bool],
    *,
    max_runs: int = 20,
) -> ResumedRun[R]:
    """Results for all ``units``, with as few of them as possible processed twice.

    ``process(region)`` gets a slice of the units and returns one result for each, in order. It may
    return fewer, or be a generator, which is then stopped at the first wrong result.
    ``check(unit, result)`` tells whether a result is sound and belongs to its unit.

    The first run gets everything. The sound results up to the first wrong one are kept, and the
    next run begins there. If a run gives nothing sound, the next one gets half as many units; when
    a smaller region has worked, twice as many. A unit that fails alone, after at least two runs
    that began with it, is put into ``failed`` and passed over.

    An exception of ``process`` ends the run like a wrong result. One of ``check`` passes through.
    After ``max_runs`` runs the units that are left are returned as ``rest``. Raises ``ValueError``
    if ``max_runs`` is below 1.
    """
    if max_runs < 1:
        raise ValueError("max_runs must be at least 1")
    done: dict[int, R] = {}
    failed: dict[int, Exception | None] = {}
    last_error: Exception | None = None
    start = runs = sent = misses = 0
    size = size_before = len(units)
    while start < len(units) and runs < max_runs:
        region = units[start : start + size]
        runs += 1
        sent += len(region)
        sound, error = _sound_part(region, process, check)
        last_error = error or last_error
        if sound:
            done.update(enumerate(sound, start))
            start += len(sound)
            misses = 0
            if len(sound) == len(region):
                size = min(2 * size, len(units))
            continue
        if not misses:
            size_before = size
        misses += 1
        if len(region) > 1:
            size = (len(region) + 1) // 2
        elif misses > 1:
            failed[start] = error
            start += 1
            misses, size = 0, size_before
    return ResumedRun(done, failed, range(start, len(units)), runs, sent, last_error)
