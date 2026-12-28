"""The usual way: whatever works for the hardest page is used for all of them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Generic, TypeVar

from velopt.io.cheap_then_full.optimized import Escalated

T = TypeVar("T")


class FullFetcher(Generic[T]):
    def __init__(self, full: Callable[[str], T], is_complete: Callable[[str, T], bool]) -> None:
        self._full, self._is_complete = full, is_complete

    def fetch(self, url: str) -> Escalated[T]:
        content = self._full(url)
        return Escalated(content, self._is_complete(url, content), by_full=True)
