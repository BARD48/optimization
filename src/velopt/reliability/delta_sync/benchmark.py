"""Ten runs over a collection of which a small part changes between two of them."""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.delta_sync.baseline import sync_all
from velopt.reliability.delta_sync.optimized import (
    Change,
    CheckpointExpired,
    SyncCheckpoint,
    sync_changes,
)


class Collection:
    """A source in memory that keeps the last ``history`` changes. Answers one row at a time."""

    def __init__(self, items: int, history: int) -> None:
        self.items = {f"item-{number}": f"text {number}" for number in range(items)}
        self._history, self._log, self._dropped = history, [], 0  # type: ignore[var-annotated]
        self.name = "collection 1"

    def put(self, item: str, value: str) -> None:
        self.items[item] = value
        self._note(Change(item, value))

    def remove(self, item: str) -> None:
        if self.items.pop(item, None) is not None:
            self._note(Change(item, deleted=True))

    def _note(self, change: Change[str]) -> None:
        self._log.append(change)
        if len(self._log) > self._history:
            self._dropped += len(self._log) - self._history
            del self._log[: -self._history]

    def identity(self) -> str:
        return self.name

    def position(self) -> str:
        return str(self._dropped + len(self._log))

    def list_all(self) -> Iterator[tuple[str, str]]:
        for item in list(self.items):
            if item in self.items:
                yield item, self.items[item]

    def changes(self, since: str) -> Iterator[Change[str]]:
        start = int(since) - self._dropped
        if start < 0:
            raise CheckpointExpired(since)
        yield from self._log[start:]


@dataclass(frozen=True)
class Work:
    items: int
    changes: int
    runs: int = 10


@dataclass(frozen=True)
class Synced:
    copies: list[dict[str, str]]
    rows_read: int


def _change(source: Collection, count: int, run: int) -> None:
    pick = random.Random(run)
    for number in range(count):
        item = f"item-{pick.randrange(len(source.items) + 5)}"
        if pick.random() < 0.2:
            source.remove(item)
        else:
            source.put(item, f"run {run}, change {number}")


def _full(work: Work) -> Synced:
    source, copy, copies, read = Collection(work.items, 10**6), {}, [], 0  # type: ignore[var-annotated]
    for run in range(work.runs):
        read += sync_all(source, copy)
        copies.append(dict(copy))
        _change(source, work.changes, run)
    return Synced(copies, read)


def _delta(work: Work) -> Synced:
    source, copy, copies, read = Collection(work.items, 10**6), {}, [], 0  # type: ignore[var-annotated]
    saved: list[SyncCheckpoint] = []
    for run in range(work.runs):
        report = sync_changes(source, copy, saved[-1] if saved else None, saved.append)
        read += report.read
        copies.append(dict(copy))
        _change(source, work.changes, run)
    return Synced(copies, read)


SUITE = Suite(
    technique="reliability.delta_sync",
    variants=(Variant("list everything", _full), Variant("changes only", _delta)),
    datasets={
        "small": lambda: Work(2_000, 40),
        "medium": lambda: Work(8_000, 100),
        "large": lambda: Work(30_000, 400),
    },
    equivalent=lambda a, b: a.copies == b.copies,
    observe=lambda synced: {"rows_read": synced.rows_read},
    time_is_secondary=True,
    notes="the source is in memory, so a row costs next to nothing; over a network it does not",
)
