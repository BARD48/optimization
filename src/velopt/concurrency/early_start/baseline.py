"""The usual way: await one input after the other."""

from __future__ import annotations

from collections.abc import AsyncIterator, Coroutine, Generator
from contextlib import asynccontextmanager
from typing import Any

#: No default: an error is raised. Also: no result yet.
_RAISE = object()


class _Later:
    """An input that starts when it is awaited for the first time."""

    def __init__(self, work: Coroutine[Any, Any, Any], default: Any = _RAISE) -> None:
        self.work, self.default = work, default
        self.result: Any = _RAISE

    async def _run(self) -> Any:
        if self.result is _RAISE:
            try:
                self.result = await self.work
            except Exception:
                if self.default is _RAISE:
                    raise
                self.result = self.default
        return self.result

    def __await__(self) -> Generator[Any, None, Any]:
        return self._run().__await__()


class SequentialInputs:
    """The same methods as the early inputs, but nothing runs before it is awaited."""

    def __init__(self) -> None:
        self.inputs: list[_Later] = []

    def start(self, work: Coroutine[Any, Any, Any]) -> _Later:
        self.inputs.append(_Later(work))
        return self.inputs[-1]

    def optional(self, work: Coroutine[Any, Any, Any], default: Any) -> _Later:
        self.inputs.append(_Later(work, default))
        return self.inputs[-1]


@asynccontextmanager
async def one_after_another() -> AsyncIterator[SequentialInputs]:
    scope = SequentialInputs()
    try:
        yield scope
    finally:
        for one in scope.inputs:
            one.work.close()
