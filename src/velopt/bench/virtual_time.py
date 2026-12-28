"""Runs asyncio code in virtual time: the clock jumps to the next timer instead of waiting for it.

For benchmarks and tests. A minute of waiting takes no time and always gives the same numbers, and
code that waits for something that can never come fails at once instead of hanging.
"""

from __future__ import annotations

import asyncio
import gc
import selectors
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class _JumpingSelector(selectors.SelectSelector):
    """Moves its clock forward by the time it was asked to wait."""

    def __init__(self, start: float) -> None:
        super().__init__()
        self.now = start

    def select(self, timeout: float | None = None) -> list[tuple[selectors.SelectorKey, int]]:
        if timeout is None:
            raise RuntimeError("every task waits, and no timer is left that could wake one")
        self.now += max(0.0, timeout)
        return super().select(0)


class VirtualTimeLoop(asyncio.SelectorEventLoop):
    """An event loop without real waiting. Threads and sockets cannot wake it."""

    def __init__(self, start: float = 1000.0) -> None:
        self._jumping = _JumpingSelector(start)
        super().__init__(self._jumping)
        # Timers closer together than the clock's resolution run together, too early. That of the
        # real clock, 16 ms on Windows, says nothing about this one.
        self._clock_resolution = 1e-9

    def time(self) -> float:
        return self._jumping.now


def run_virtual(main: Coroutine[Any, Any, T], *, strict: bool = False, start: float = 1000.0) -> T:
    """Like ``asyncio.run``, in virtual time. The clock of the loop begins at ``start``.

    With ``strict``, a task that is still there at the end, or an error that the loop had to report
    because nobody looked at it, raises ``AssertionError``.
    """
    reported: list[str] = []

    async def watched() -> tuple[T, list[str]]:
        loop = asyncio.get_running_loop()
        if strict:
            loop.set_exception_handler(lambda _, context: reported.append(repr(context)))
        result = await main
        others = asyncio.all_tasks() - {asyncio.current_task()}
        return result, [repr(task) for task in others]

    with asyncio.Runner(loop_factory=lambda: VirtualTimeLoop(start)) as runner:
        result, left = runner.run(watched())
        if strict:
            gc.collect()
            assert not left, f"tasks left behind: {left}"
            assert not reported, f"errors nobody looked at: {reported}"
    return result
