"""Stop a preparation phase at its budget, close it inside the output, and go on from there.

Some producers write two things into one output: first a preparation (a plan, a draft), between an
opening and a closing marker, then the visible part. Sometimes the preparation eats the whole
budget. Starting over without it throws away what was worked out. Here the stream is stopped, the
preparation is closed properly inside the partial output, and the producer is asked to continue.
"""

from __future__ import annotations

import asyncio
import contextlib
import math
import time
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Limit = Literal["size", "seconds", "end"]
Kind = Literal["first", "continued", "restarted"]
#: A piece of output, or what the producer says it has used (added up by name).
Chunk = str | Mapping[str, float]

_END: Any = object()


@dataclass
class PhaseCall:
    """One call of the producer. ``received`` is the size of the text that arrived from it;
    ``usage`` what it reported itself. A call that was stopped may not have reported."""

    kind: Kind
    received: float = 0
    usage: dict[str, float] = field(default_factory=dict)


@dataclass
class PreparationReport:
    """Filled while the output is read. ``cut`` says why the preparation was closed by force."""

    calls: list[PhaseCall] = field(default_factory=list)
    cut: Limit | None = None

    @property
    def received(self) -> float:
        return sum(call.received for call in self.calls)

    @property
    def usage(self) -> dict[str, float]:
        total: dict[str, float] = {}
        for call in self.calls:
            for name, amount in call.usage.items():
                total[name] = total.get(name, 0) + amount
        return total


class PreparationOverrun(Exception):
    """No complete output: a total budget is spent (``size``, ``seconds``), or the second call
    ended before its visible part (``end``). ``started``: visible text had been handed out."""

    def __init__(self, limit: Limit, *, started: bool) -> None:
        reason = "the stream ended" if limit == "end" else f"the total budget of {limit} is spent"
        where = "in the middle of" if started else "before any"
        super().__init__(f"{reason} {where} visible output")
        self.limit, self.started = limit, started


class _Splitter:
    """Separates the preparation from the visible part, however the chunks are cut."""

    def __init__(self, opening: str, closing: str, kind: Kind) -> None:
        self.opening, self.closing, self.kind = opening, closing, kind
        self.state: Literal["head", "inside", "visible"] = "head"
        if kind == "first" and not opening:
            self.state = "inside"
        elif kind == "restarted" and not opening:
            self.state = "visible"
        self.head = self.lead = self.tail = ""
        self.inside: list[str] = []

    def feed(self, text: str) -> str:
        """The visible part of ``text``, possibly empty."""
        if self.state == "visible":
            return text
        if self.state == "inside":
            joined = self.tail + text
            found = joined.find(self.closing)
            if found < 0:
                self.inside.append(text)
                self.tail = joined[max(0, len(joined) - len(self.closing) + 1) :]
                return ""
            self.state = "visible"
            return joined[found + len(self.closing) :]
        self.head += text
        start = self.head.lstrip()
        # A continuation may repeat the closing marker that was added for it.
        if self.kind == "continued" and start.startswith(self.closing):
            rest, self.head = start[len(self.closing) :], ""
            return self.feed(rest) if rest else ""
        if self.opening and start.startswith(self.opening):
            self.lead = self.head[: len(self.head) - len(start)]
            self.state, self.head = "inside", ""
            rest = start[len(self.opening) :]
            return self.feed(rest) if rest else ""
        expected = [self.opening] if self.opening else []
        if self.kind == "continued":
            expected.append(self.closing)
        if any(marker.startswith(start) for marker in expected):
            return ""  # cannot tell yet
        self.state = "visible"
        visible, self.head = self.head, ""
        return visible

    def partial(self, note: str) -> str:
        """The output so far with the preparation closed, exactly once."""
        content = "".join(self.inside)
        for size in range(min(len(self.closing) - 1, len(content)), 0, -1):
            if content.endswith(self.closing[:size]):  # the marker was just arriving
                content = content[:-size]
                break
        return f"{self.lead}{self.opening}{content}{note}{self.closing}"


async def close_preparation(
    start: Callable[[bool], AsyncIterable[Chunk]],
    resume: Callable[[str], AsyncIterable[Chunk]] | None,
    *,
    opening: str,
    closing: str,
    note: str = "",
    phase_size: float = math.inf,
    phase_seconds: float = math.inf,
    total_size: float = math.inf,
    total_seconds: float = math.inf,
    size: Callable[[str], float] = len,
    report: PreparationReport | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncGenerator[str, None]:
    """Yield the visible part of ``start(True)``, without the preparation and its markers.

    An output has a preparation if it begins (white space aside) with ``opening`` and ends it with
    the first ``closing``. ``opening=""`` means that the producer is inside from its first
    character. Everything received until the closing marker counts against ``phase_size`` and
    ``phase_seconds``. If one is exceeded, or the stream ends inside, it is closed and
    ``resume(opening + preparation + note + closing)`` is read, which must return only what
    follows. A producer that cannot continue has ``resume=None``; then ``start(False)`` is read,
    the same without preparation. There is one second call at most. A closing marker, or a new
    preparation, at its beginning is dropped.

    ``total_size`` and ``total_seconds`` cover both calls; when they are spent, or the second call
    ends with nothing visible, :class:`PreparationOverrun` is raised. Errors of the producer are
    raised unchanged. Streams are closed in every case, the first before the second is opened; use
    ``contextlib.aclosing``. For one event loop.
    """
    if not closing:
        raise ValueError("closing must not be empty")
    if closing in note:
        raise ValueError("the note must not hold the closing marker")
    if not (0 < phase_size <= total_size and 0 < phase_seconds <= total_seconds):
        raise ValueError("budgets must be above 0 and those of the phase not above the totals")
    report = PreparationReport() if report is None else report
    began, used, started = clock(), 0.0, False
    partial = ""
    kind: Kind = "first"
    while True:
        call = PhaseCall(kind)
        report.calls.append(call)
        splitter = _Splitter(opening, closing, kind)
        if kind == "first":
            stream = start(True)
        elif kind == "continued":
            assert resume is not None
            stream = resume(partial)
        else:
            stream = start(False)
        items = aiter(stream)
        cut: Limit | None = None
        try:
            while True:
                limited = kind == "first" and splitter.state != "visible"
                seconds = min(total_seconds, phase_seconds) if limited else total_seconds
                item = await _next(items, began + seconds - clock())
                if item is None:
                    if seconds == total_seconds:
                        raise PreparationOverrun("seconds", started=started)
                    cut = "seconds"
                    break
                if item is _END:
                    break
                (chunk,) = item
                if not isinstance(chunk, str):
                    for name, amount in chunk.items():
                        call.usage[name] = call.usage.get(name, 0) + amount
                    continue
                amount = size(chunk)
                call.received += amount
                used += amount
                visible = splitter.feed(chunk)
                if used > total_size:
                    raise PreparationOverrun("size", started=started)
                if visible:
                    started = True
                    yield visible
                elif kind == "first" and splitter.state != "visible" and used > phase_size:
                    cut = "size"
                    break
        finally:
            await _close(items)
        if cut is None and splitter.state == "head" and splitter.head:
            started = True
            yield splitter.head  # a short output that only looked like a marker
            return
        if kind == "first":
            if cut is None and splitter.state != "inside":
                return
            report.cut = cut or "end"
            if resume is None:
                kind = "restarted"
            else:
                partial, kind = splitter.partial(note), "continued"
        else:
            if not started:
                raise PreparationOverrun("end", started=False)
            return


async def _next(items: AsyncIterator[Any], left: float) -> Any:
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
        with contextlib.suppress(Exception):  # it says nothing about the output
            await close()
