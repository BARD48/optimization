"""One bad item must not end the work on all the others, and must not be forgotten either.

Each item is guarded on its own. Failures are counted, the first ones are kept with their reason,
and many of them in a row end the sweep, because then it is not the items that are broken.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, TypeVar

T = TypeVar("T")

_LONGEST_TEXT = 200


@dataclass(frozen=True, slots=True)
class ItemFailure:
    """Text only: an exception object would keep its whole call stack in memory."""

    index: int
    item: str
    kind: str
    message: str


@dataclass(frozen=True, slots=True)
class SweepReport:
    done: int
    failed: int
    #: The first failures, at most ``keep_failures`` of them. ``failed`` counts all.
    failures: tuple[ItemFailure, ...]
    #: ``True`` when too many items in a row failed; the items after that were not touched.
    stopped: bool

    @property
    def ok(self) -> bool:
        return not self.failed


def sweep(
    items: Iterable[T],
    work: Callable[[T], object],
    *,
    describe: Callable[[T], str] | None = None,
    max_in_a_row: int | None = 20,
    keep_failures: int = 100,
) -> SweepReport:
    """Call ``work`` with every item, in order, and report what failed.

    An ``Exception`` raised by ``work`` counts against that item. Errors of the process go through
    at once: ``MemoryError``, also inside an exception group, and everything that is not an
    ``Exception``, such as ``KeyboardInterrupt``, ``SystemExit`` and asyncio's cancellation. So do
    errors of ``items`` itself, since nobody knows then what was still to come.

    ``describe`` names an item in the report, for instance by its id; without it only the index is
    kept. ``max_in_a_row=None`` never stops early.
    """
    tally = _Tally(describe, max_in_a_row, keep_failures)
    for index, item in enumerate(items):
        try:
            work(item)
        except Exception as error:
            if tally.failed_item(index, item, error):
                break
        else:
            tally.done_item()
    return tally.report()


async def sweep_async(
    items: Iterable[T],
    work: Callable[[T], Awaitable[object]],
    *,
    describe: Callable[[T], str] | None = None,
    max_in_a_row: int | None = 20,
    keep_failures: int = 100,
) -> SweepReport:
    """Like :func:`sweep`, one item after the other, with a ``work`` that is awaited.

    Cancelling the task ends the sweep during the current item.
    """
    tally = _Tally(describe, max_in_a_row, keep_failures)
    for index, item in enumerate(items):
        try:
            await work(item)
        except Exception as error:
            if tally.failed_item(index, item, error):
                break
        else:
            tally.done_item()
    return tally.report()


@dataclass(slots=True)
class _Tally:
    describe: Callable[[Any], str] | None
    max_in_a_row: int | None
    keep_failures: int
    done: int = 0
    failed: int = 0
    in_a_row: int = 0
    stopped: bool = False
    kept: list[ItemFailure] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.max_in_a_row is not None and self.max_in_a_row < 1:
            raise ValueError("max_in_a_row must be at least 1, or None")
        if self.keep_failures < 0:
            raise ValueError("keep_failures cannot be negative")

    def done_item(self) -> None:
        self.done += 1
        self.in_a_row = 0

    def failed_item(self, index: int, item: Any, error: Exception) -> bool:
        """Note the failure. Returns whether to stop; raises what is not the item's fault."""
        if isinstance(error, MemoryError) or (
            isinstance(error, ExceptionGroup) and error.subgroup(MemoryError)
        ):
            raise error
        self.failed += 1
        self.in_a_row += 1
        if len(self.kept) < self.keep_failures:
            name = _text(self.describe, item) if self.describe else ""
            self.kept.append(ItemFailure(index, name, type(error).__name__, _text(str, error)))
        self.stopped = self.max_in_a_row is not None and self.in_a_row >= self.max_in_a_row
        return self.stopped

    def report(self) -> SweepReport:
        return SweepReport(self.done, self.failed, tuple(self.kept), self.stopped)


def _text(make: Callable[[Any], str], of: Any) -> str:
    """A short text. Making it may fail too: a broken item often cannot even be printed."""
    try:
        text = str(make(of))
    except Exception as error:
        return f"<not printable: {type(error).__name__}>"
    return text if len(text) <= _LONGEST_TEXT else text[: _LONGEST_TEXT - 3] + "..."
