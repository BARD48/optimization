"""The usual way: expand the content for each request."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any


class ExpandedEachTime:
    """The interface of ``VersionedCache``; every caller gets a new object of its own."""

    def __init__(self, expand: Callable[[str | bytes], Any]) -> None:
        self._expand = expand

    def get(
        self, name: Hashable, version: Hashable, content: str | bytes, *, published: bool
    ) -> Any:
        return self._expand(content)
