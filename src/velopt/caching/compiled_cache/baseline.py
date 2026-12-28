"""The usual way: compile the source at each call."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, TypeVar

C = TypeVar("C")


class CompiledEachTime(Generic[C]):
    """The interface of ``CompiledCache``; nothing is kept."""

    def __init__(self, compile: Callable[..., C]) -> None:
        self._compile = compile

    def get(self, source: Any, /, **options: Any) -> C:
        return self._compile(source, **options)
