"""Start the next stage on the first finished piece, not on the whole.

One stage produces a text bit by bit, the next one is slow: it translates, checks or speaks it. A
sentence that is closed will not change any more, so the slow stage can begin with it while the
rest is still being written.
"""

from __future__ import annotations

import asyncio
import re
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

R = TypeVar("R")

_SENTENCE = re.compile(r"[.!?…]+[\"'”’»)\]]*\s+|\n\s*\n\s*")


def sentence_end(text: str) -> int:
    """Where the first sentence or paragraph ends, with the space that follows it, or 0.

    Without that space nothing is closed yet: "3." may become "3.14". An abbreviation such as
    "e.g. " counts as an end; that makes a short piece, but loses nothing.
    """
    found = _SENTENCE.search(text, len(text) - len(text.lstrip()))
    return found.end() if found else 0


@dataclass(frozen=True)
class Correction:
    """From the source: only the first ``keep`` characters so far are right; ``text`` follows."""

    keep: int
    text: str = ""


class CorrectionTooLate(Exception):
    """The source corrected text that had already been delivered."""


@dataclass(frozen=True)
class Piece(Generic[R]):
    """A piece of the text and what the stage made of it."""

    text: str
    result: R


@dataclass
class _Closed(Generic[R]):
    text: str
    task: asyncio.Task[R] | None = None


class PieceStream(Generic[R]):
    """Runs ``stage(piece)`` for each piece of a growing text as soon as the piece is closed.

    ``closed_end(text)`` says where the first closed piece of ``text`` ends, or 0. At most
    ``in_flight`` pieces are being worked on or wait, finished, for their delivery. If the very
    first piece is shorter than ``shortest`` characters, it waits up to ``hold`` seconds for the
    next one, because a slow stage should not begin with one word. For one event loop.
    """

    def __init__(
        self,
        stage: Callable[[str], Awaitable[R]],
        *,
        closed_end: Callable[[str], int] = sentence_end,
        in_flight: int = 3,
        shortest: int = 20,
        hold: float = 0.3,
    ) -> None:
        if in_flight < 1 or shortest < 0 or hold < 0:
            raise ValueError("in_flight >= 1, shortest >= 0 and hold >= 0 must hold")
        self.stage, self.closed_end = stage, closed_end
        self.in_flight, self.shortest, self.hold = in_flight, shortest, hold

    async def over(self, source: AsyncIterable[str | Correction]) -> AsyncGenerator[Piece[R], None]:
        """Read ``source`` to its end and yield all pieces in their order.

        The source yields more text, or a :class:`Correction`. A correction withdraws the pieces it
        touches: their work is cancelled and the new text is cut again. If one of them was already
        delivered, nothing more is, and :class:`CorrectionTooLate` is raised.

        The texts of all pieces together are the whole text. An error of the stage is raised in
        the place of its piece. An error of the source is raised after the pieces that were closed
        before it. When this generator ends, for whatever reason, no task is left; if you stop
        reading early, close it, for example with ``contextlib.aclosing``.
        """
        run = _Run(self)
        reader = asyncio.ensure_future(run.read(source))
        reader.add_done_callback(run.wake)
        try:
            while True:
                first = run.pieces[0].task if run.pieces else None
                if first is not None and first.done():
                    yield run.deliver(first)
                elif reader.done() and not run.pieces:
                    reader.result()
                    return
                else:
                    run.changed.clear()
                    await run.changed.wait()
        finally:
            run.stop()
            await _end([reader, *run.occupied])


class _Run(Generic[R]):
    """One text on its way. All methods but ``read`` run without a pause."""

    def __init__(self, stream: PieceStream[R]) -> None:
        self.stream = stream
        self.open = ""  # behind the last closed piece
        self.pieces: deque[_Closed[R]] = deque()  # closed and not yet delivered
        self.delivered = 0  # characters
        self.occupied: set[asyncio.Task[R]] = set()
        self.changed = asyncio.Event()
        self.timer: asyncio.TimerHandle | None = None
        self.held_enough = False
        self.stopped = False

    async def read(self, source: AsyncIterable[str | Correction]) -> None:
        try:
            async for part in source:
                if isinstance(part, Correction):
                    self.correct(part)
                else:
                    self.open += part
                    self.cut()
        finally:
            close = getattr(source, "aclose", None)
            if close is not None:
                await close()
        self.held_enough = True
        self.cut()
        if self.open:
            self.pieces.append(_Closed(self.open))
            self.open = ""
            self.start_more()

    def correct(self, correction: Correction) -> None:
        start = self.delivered + sum(len(piece.text) for piece in self.pieces)
        keep, rest = correction.keep, self.open
        if not 0 <= keep <= start + len(rest):
            raise ValueError(f"cannot keep {keep} of {start + len(rest)} characters")
        while self.pieces and start > keep:
            piece = self.pieces.pop()
            start -= len(piece.text)
            rest = piece.text + rest
            if piece.task is not None:
                piece.task.cancel()
                piece.task.add_done_callback(self.withdrawn)
        if start > keep:
            raise CorrectionTooLate(f"{start} characters were delivered, only {keep} were right")
        if not start:
            self.stop_timer()
            self.held_enough = False
        self.open = rest[: keep - start] + correction.text
        self.cut()

    def cut(self) -> None:
        while end := self.next_end():
            self.pieces.append(_Closed(self.open[:end]))
            self.open = self.open[end:]
        self.start_more()

    def next_end(self) -> int:
        closed_end, shortest = self.stream.closed_end, self.stream.shortest
        end = closed_end(self.open)
        if not end or self.delivered or self.pieces:
            return end
        while end < shortest and (more := closed_end(self.open[end:])):
            end += more
        if end >= shortest or self.held_enough:
            self.stop_timer()
            return end
        if self.timer is None and not self.stopped:
            loop = asyncio.get_running_loop()
            self.timer = loop.call_later(self.stream.hold, self.hold_is_over)
        return 0

    def hold_is_over(self) -> None:
        self.held_enough = True
        self.cut()

    def stop_timer(self) -> None:
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    def stop(self) -> None:
        """From now on nothing is started any more."""
        self.stopped = True
        self.stop_timer()

    def start_more(self) -> None:
        if self.stopped:
            return
        for piece in self.pieces:
            if piece.task is None:
                if len(self.occupied) >= self.stream.in_flight:
                    return
                piece.task = asyncio.ensure_future(self.work(piece.text))
                self.occupied.add(piece.task)
                piece.task.add_done_callback(self.wake)

    async def work(self, text: str) -> R:
        return await self.stream.stage(text)

    def wake(self, _: object) -> None:
        self.changed.set()

    def withdrawn(self, task: asyncio.Task[R]) -> None:
        """Its place is free only now: the stage may have needed time to stop."""
        if not task.cancelled():
            task.exception()  # seen, and of no interest any more
        self.occupied.discard(task)
        self.start_more()

    def deliver(self, task: asyncio.Task[R]) -> Piece[R]:
        piece = Piece(self.pieces[0].text, task.result())
        self.pieces.popleft()
        self.delivered += len(piece.text)
        self.occupied.discard(task)
        self.start_more()
        return piece


async def _end(tasks: list[asyncio.Future[Any]]) -> None:
    """Cancel each once and wait for all, also if the caller is cancelled in the meantime."""
    for task in tasks:
        task.cancel()
    held_back = None
    while running := [task for task in tasks if not task.done()]:
        try:
            await asyncio.wait(running)
        except asyncio.CancelledError as error:
            held_back = error
    for task in tasks:
        if not task.cancelled():
            task.exception()  # seen: the event loop need not report it
    if held_back is not None:
        raise held_back
