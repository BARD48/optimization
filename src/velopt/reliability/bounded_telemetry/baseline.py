"""The usual way: a list that is sent, by whoever adds the item that fills the batch."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class TelemetryList(Generic[T]):
    """The caller waits for the collector. If sending fails, the list keeps growing."""

    def __init__(self, send: Callable[[list[T]], object], *, batch: int = 500) -> None:
        self.batch = batch
        self._send = send
        self._items: list[T] = []

    def add(self, item: T) -> None:
        self._items.append(item)
        if len(self._items) >= self.batch:
            self.flush()

    def flush(self) -> None:
        while self._items:
            self._send(self._items[: self.batch])
            del self._items[: self.batch]

    def close(self) -> None:
        self.flush()
