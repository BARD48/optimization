"""The usual way: take a slot at the start and give it back on the last line."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Protocol, TypeVar

T = TypeVar("T")


class SlotsLike(Protocol):
    def acquire(self) -> object: ...

    def release(self) -> object: ...


def handle(slots: SlotsLike, work: Callable[[], T]) -> T:
    """An error in ``work`` skips the last line but one."""
    slots.acquire()
    result = work()
    slots.release()
    return result


def stream(slots: SlotsLike, items: Iterable[T]) -> Iterator[T]:
    """The slot is taken now, so that a full service can refuse before it answers."""
    slots.acquire()

    def body() -> Iterator[T]:
        yield from items
        slots.release()  # reached only by a client that reads to the end

    return body()
