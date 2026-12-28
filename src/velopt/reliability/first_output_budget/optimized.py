"""Reads a stream that may lose itself in preparations before it says anything useful.

Some producers have an optional phase in front of their output: they plan, sort, look around. With
one large cap for everything, a phase that does not end uses up the whole cap, and nothing has come
out. Here the time until the first useful output has a smaller budget. When it is spent, the stream
is closed and opened once more without the optional phase.
"""

from __future__ import annotations

import asyncio
import contextlib
import math
import time
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Callable
from typing import Any, Literal, TypeVar

T = TypeVar("T")

_END: Any = object()


class OutputCut(Exception):
    """The stream was given up. ``limit``: ``seconds``, ``size``, or ``end`` if it just ended.

    ``started`` says whether useful output had been handed out before. What was handed out is good,
    but there is an end missing.
    """

    def __init__(self, limit: Literal["seconds", "size", "end"], *, started: bool) -> None:
        reason = "the stream ended" if limit == "end" else f"the budget of {limit} is spent"
        super().__init__(
            f"{reason} {'in the middle of' if started else 'before any'} useful output"
        )
        self.limit, self.started = limit, started


async def first_within(
    open_stream: Callable[[bool], AsyncIterable[T]],
    useful: Callable[[T], bool],
    *,
    first_seconds: float,
    total_seconds: float,
    first_size: float = math.inf,
    total_size: float = math.inf,
    size: Callable[[T], float] = len,  # type: ignore[assignment]
    on_retry: Callable[[OutputCut], object] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncGenerator[T, None]:
    """Yield the items of ``open_stream(True)`` from the first one that is ``useful``.

    Until that item, the stream may use ``first_seconds`` and items with a ``size`` of
    ``first_size`` together. If it needs more, or ends without a useful item, it is closed,
    ``on_retry`` is told, and ``open_stream(False)`` is read instead: the same without the optional
    phase. There is no third attempt.

    The totals count from the beginning, both attempts included. They alone hold after the first
    useful item and in the second attempt. When one is spent, or the second attempt ends without a
    useful item, :class:`OutputCut` is raised. Items before the first useful one are not handed out.

    Errors of the stream are raised as they are and are not repeated. The stream is closed in any
    case, also when the consumer leaves; use ``contextlib.aclosing``. ``size`` is only called if
    there is a limit of size.
    """
    if not (0 < first_seconds <= total_seconds and 0 < first_size <= total_size):
        raise ValueError("budgets must be above 0 and the first ones not above the totals")
    sized = min(first_size, total_size) < math.inf
    began, used = clock(), 0.0
    for optional_phase in (True, False):
        seconds, room = (
            (first_seconds, first_size) if optional_phase else (total_seconds, total_size)
        )
        started = False
        items = aiter(open_stream(optional_phase))
        try:
            while True:
                item = await _next(items, began + seconds - clock())
                if item is None:
                    cut = OutputCut("seconds", started=started)
                    break
                if item is _END:
                    if started:
                        return
                    cut = OutputCut("end", started=False)
                    break
                (value,) = item
                if sized:
                    used += size(value)
                if not started and useful(value):
                    started, seconds, room = True, total_seconds, total_size
                if used > room:
                    cut = OutputCut("size", started=started)
                    break
                if started:
                    yield value
        finally:
            await _close(items)
        if started or not optional_phase:
            raise cut
        if on_retry is not None:
            on_retry(cut)


async def _next(items: AsyncIterator[T], left: float) -> Any:
    """``(item,)``, or ``_END``, or ``None`` when no time is left."""
    if left <= 0:
        return None
    timer = asyncio.timeout(None if left == math.inf else left)
    try:
        async with timer:
            return (await anext(items),)
    except StopAsyncIteration:
        return _END
    except TimeoutError:
        if timer.expired():
            return None
        raise  # one of the producer's own


async def _close(items: AsyncIterator[Any]) -> None:
    close = getattr(items, "aclose", None)
    if close is not None:
        with contextlib.suppress(Exception):  # it says nothing about the items
            await close()
