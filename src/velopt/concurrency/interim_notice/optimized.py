"""Fill a long silence before an answer with a short, clearly marked statement about the step.

The statement is asked for early, beside the main work, and is delivered only if nothing real has
arrived for a threshold. It never delays real output: the read of the output goes on all the time,
and an item that is there is delivered first. The total time stays the same; what gets shorter is
the longest silence.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")
_END: Any = object()
_SLACK = 1e-6  # a timer may wake a hair before the time it was set for


@dataclass(frozen=True)
class Notice:
    """Not a part of the output. ``fixed`` says that it is one of the given fixed texts."""

    text: str
    step: str
    fixed: bool


@dataclass
class NoticeCounts:
    """``late``, ``failed`` and ``rejected`` count statements that could not be used when due."""

    asked: int = 0
    written: int = 0
    fixed: int = 0
    late: int = 0
    failed: int = 0
    rejected: int = 0


class InterimNotices:
    """For one answer: call :meth:`step` as the work goes on and read it through :meth:`watch`.

    ``write(step)`` returns one short statement about that step; with ``None`` only the ``fixed``
    texts are used. It is asked ``ask_after`` seconds after the last delivery, and a notice is due
    ``after`` seconds after it, at least ``gap`` seconds after the notice before, at most ``most``
    times. A statement that is not ready then is cancelled, and one of ``fixed`` is used instead,
    in turn and never the same twice in a row; without any, nothing is said and the next try is
    ``gap`` seconds later. ``accept(text)`` can turn a written statement down. With
    ``only_before_output`` no notice follows the first item of the output.

    ``clock`` and ``sleep`` belong together; the clock is that of the event loop by default. For
    one event loop; not thread-safe.
    """

    def __init__(
        self,
        write: Callable[[str], Awaitable[str]] | None = None,
        *,
        after: float = 3.0,
        ask_after: float = 0.5,
        gap: float = 6.0,
        most: int = 3,
        fixed: tuple[str, ...] = (),
        accept: Callable[[str], bool] | None = None,
        only_before_output: bool = True,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        if not after > 0 or not 0 <= ask_after <= after or not gap > 0 or most < 0:
            raise ValueError("after > 0, 0 <= ask_after <= after, gap > 0 and most >= 0")
        self._write, self._accept = write, accept
        self._after, self._ask_after, self._gap, self._most = after, ask_after, gap, most
        self._fixed, self._next_fixed = tuple(fixed), 0
        self._once = only_before_output
        self._clock, self._sleep = clock, sleep
        self._step = ""
        self._writer: asyncio.Task[str] | None = None
        self._dropped: set[asyncio.Task[Any]] = set()
        self._wake = asyncio.Event()
        self._coming = False
        self._shown = 0
        self._last_text: str | None = None
        self._started = False
        self.counts = NoticeCounts()

    def step(self, name: str) -> None:
        """Say which step is running now. A statement about another step is given up."""
        if name != self._step:
            self._step = name
            self._drop_writer()
            self._wake.set()

    def output_begins(self) -> None:
        """Real output is on its way: say nothing until it has been delivered."""
        self._coming = True
        self._drop_writer()
        self._wake.set()

    async def watch(self, source: AsyncIterable[T]) -> AsyncGenerator[T | Notice, None]:
        """Yield the items of ``source`` unchanged, and :class:`Notice` objects in its silences.

        Keep them apart with ``isinstance(item, Notice)``. Silence is counted from the moment the
        consumer asks. An error of the source is passed on; errors of ``write`` and ``accept``
        are only counted. When this generator ends, the source is closed and the writer
        cancelled; use ``contextlib.aclosing`` so that this happens at once.
        """
        if self._started:
            raise RuntimeError("one InterimNotices is for one answer")
        self._started = True
        clock = self._clock or asyncio.get_running_loop().time
        items = aiter(source)
        read: asyncio.Task[T] | None = None
        since = clock()  # the last delivery, or the start
        noticed = float("-inf")  # the last notice, or the last try
        begun = False
        try:
            while True:
                if read is None:
                    read = asyncio.create_task(_next(items))
                if not read.done():
                    quiet_from = max(since, noticed)
                    due = max(since + self._after, noticed + self._gap)
                    wanted = self._shown < self._most and not self._coming
                    wanted = wanted and not (self._once and begun)
                    now = clock()
                    if wanted and now >= due - _SLACK:
                        notice = self._take()
                        noticed = now
                        if notice is not None:
                            self._shown += 1
                            yield notice
                        continue
                    wake_at = due if wanted else None
                    if wanted and self._write is not None and self._writer is None:
                        ask_at = quiet_from + self._ask_after
                        if now >= ask_at - _SLACK:
                            self._ask()
                        else:
                            wake_at = ask_at
                    await self._wait(read, None if wake_at is None else wake_at - now)
                    continue
                item = read.result()
                read = None
                if item is _END:
                    return
                begun = True
                self._coming = False
                self._drop_writer()
                yield item
                since = clock()
        finally:
            self._drop_writer()
            if read is not None:
                read.cancel()
                self._dropped.add(read)
            if self._dropped:
                await asyncio.gather(*self._dropped, return_exceptions=True)
            close = getattr(items, "aclose", None)
            if close is not None:
                await close()

    async def _wait(self, read: asyncio.Task[Any], seconds: float | None) -> None:
        """Until the read ends, the time has passed or ``step`` or ``output_begins`` is called."""
        self._wake.clear()
        waking: list[asyncio.Task[Any]] = [asyncio.create_task(self._wake.wait())]
        if seconds is not None:

            async def timer() -> None:
                await self._sleep(max(0.0, seconds))

            waking.append(asyncio.create_task(timer()))
        try:
            await asyncio.wait({read, *waking}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in waking:
                self._drop(task)

    def _ask(self) -> None:
        write, step = self._write, self._step
        assert write is not None

        async def statement() -> str:
            return await write(step)

        self.counts.asked += 1
        self._writer = asyncio.create_task(statement())
        # A failure of a statement nobody takes is not an error worth a warning.
        self._writer.add_done_callback(lambda task: task.cancelled() or task.exception())

    def _take(self) -> Notice | None:
        writer, self._writer = self._writer, None
        if writer is not None:
            text = None
            if not writer.done():
                self.counts.late += 1
                self._drop(writer)
            elif writer.cancelled() or writer.exception() is not None:
                self.counts.failed += 1
            else:
                text = writer.result()
                if not self._usable(text):
                    self.counts.rejected += 1
                    text = None
            if text is not None:
                self.counts.written += 1
                self._last_text = text
                return Notice(text, self._step, False)
        for _ in range(len(self._fixed)):
            text = self._fixed[self._next_fixed]
            self._next_fixed = (self._next_fixed + 1) % len(self._fixed)
            if text != self._last_text:
                self.counts.fixed += 1
                self._last_text = text
                return Notice(text, self._step, True)
        return None

    def _usable(self, text: object) -> bool:
        if not isinstance(text, str) or not text.strip() or text == self._last_text:
            return False
        try:
            return self._accept is None or bool(self._accept(text))
        except Exception:
            return False

    def _drop_writer(self) -> None:
        if self._writer is not None:
            self._drop(self._writer)
            self._writer = None

    def _drop(self, task: asyncio.Task[Any]) -> None:
        """Cancel without waiting: real output must not wait for a slow cleanup."""
        if not task.done():
            task.cancel()
            self._dropped.add(task)
            task.add_done_callback(self._dropped.discard)


async def _next(items: AsyncIterator[T]) -> T:
    """The next item or ``_END``, because a task cannot end with ``StopAsyncIteration``."""
    try:
        return await anext(items)
    except StopAsyncIteration:
        return _END  # type: ignore[no-any-return]
