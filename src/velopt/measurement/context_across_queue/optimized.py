"""Keep one trace when the work of a request goes through a queue.

A trace follows the calls of one request. A queue cuts it: the worker knows nothing of who put the
job there, starts a trace of its own, and the time the job waited appears nowhere. So the
identity of the current span is stored with the job, as a ``traceparent`` string, and the worker
takes it up as the parent of its own spans. The wait in the queue becomes a span.
"""

from __future__ import annotations

import math
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

TRACEPARENT = "traceparent"
QUEUED_AT = "queued_at"
_FORM = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})")


@dataclass(frozen=True)
class TraceContext:
    """The identity of one span: 32 and 16 lower case hex digits, neither all zeros."""

    trace_id: str
    span_id: str

    def header(self) -> str:
        return f"00-{self.trace_id}-{self.span_id}-01"


@dataclass(frozen=True)
class QueueSpan:
    """One finished span. ``start`` is wall time in seconds, ``duration`` seconds."""

    name: str
    context: TraceContext
    parent_id: str | None
    start: float
    duration: float
    attempt: int | None = None
    error: str | None = None


def parse_traceparent(value: object) -> TraceContext | None:
    """The context in a version 00 ``traceparent``, or ``None`` for anything else.

    Strict: exactly the 55 characters of the form, lower case, ids not all zeros. The flags are
    read for their form only; a sender cannot decide with them what is recorded.
    """
    if not isinstance(value, str):
        return None
    found = _FORM.fullmatch(value)
    if not found or found[1] == "0" * 32 or found[2] == "0" * 16:
        return None
    return TraceContext(found[1], found[2])


class QueueTrace:
    """Spans on both sides of a queue.

    ``record`` receives every finished span and must not raise. ``clock`` gives wall time, which
    is what producer and worker share; ``timer`` measures durations inside one process.
    ``missing`` and ``damaged`` count jobs that arrived without a usable identity. The current span
    is kept in a context variable, so threads and tasks each have their own.
    """

    def __init__(
        self,
        record: Callable[[QueueSpan], None],
        *,
        clock: Callable[[], float] = time.time,
        timer: Callable[[], float] = time.monotonic,
        new_id: Callable[[int], str] = secrets.token_hex,
    ) -> None:
        self._record, self._clock, self._timer, self._new_id = record, clock, timer, new_id
        self._current: ContextVar[TraceContext | None] = ContextVar("queue_trace", default=None)
        self._lock = threading.Lock()
        self.missing = 0
        self.damaged = 0

    @contextmanager
    def span(self, name: str) -> Iterator[TraceContext]:
        """A span below the current one, or the root of a new trace."""
        with self._open(name, self._current.get(), None) as context:
            yield context

    def carrier(self) -> dict[str, str]:
        """What to store with a job put into the queue now; empty outside of any span."""
        context = self._current.get()
        if context is None:
            return {}
        return {TRACEPARENT: context.header(), QUEUED_AT: repr(self._clock())}

    def requeued(self, carrier: Mapping[str, object]) -> dict[str, object]:
        """The carrier for a retry: the same parent, waiting from now on."""
        return {**carrier, QUEUED_AT: repr(self._clock())}

    @contextmanager
    def carry_trace(
        self, carrier: Mapping[str, object] | None, name: str, *, attempt: int = 1
    ) -> Iterator[TraceContext]:
        """Process a job under the identity stored with it.

        With a good identity two spans are children of the producer's span: ``"queue wait"`` from
        the time of queueing until now, and ``name`` for the block. Every attempt gets ids of its
        own. Without one, ``name`` is the root of a new trace and the job is counted.
        """
        if attempt < 1:
            raise ValueError("attempt starts at 1")
        stored = carrier.get(TRACEPARENT) if isinstance(carrier, Mapping) else None
        parent = parse_traceparent(stored)
        if parent is None:
            with self._lock:
                if stored is None:
                    self.missing += 1
                else:
                    self.damaged += 1
        else:
            self._waited(parent, carrier.get(QUEUED_AT), attempt)  # type: ignore[union-attr]
        with self._open(name, parent, attempt) as context:
            yield context

    def _waited(self, parent: TraceContext, queued_at: object, attempt: int) -> None:
        try:
            since = float(queued_at)  # type: ignore[arg-type]
        except (TypeError, ValueError, OverflowError):
            return
        if not math.isfinite(since) or since < 0:
            return
        # Clocks of two machines differ a little; a wait is never negative.
        waited = max(0.0, self._clock() - since)
        context = TraceContext(parent.trace_id, self._new_id(8))
        self._record(QueueSpan("queue wait", context, parent.span_id, since, waited, attempt))

    @contextmanager
    def _open(
        self, name: str, parent: TraceContext | None, attempt: int | None
    ) -> Iterator[TraceContext]:
        trace_id = parent.trace_id if parent else self._new_id(16)
        context = TraceContext(trace_id, self._new_id(8))
        token = self._current.set(context)
        start, began = self._clock(), self._timer()
        error = None
        try:
            yield context
        except BaseException as raised:
            error = type(raised).__name__
            raise
        finally:
            self._current.reset(token)
            parent_id = parent.span_id if parent else None
            duration = self._timer() - began
            self._record(QueueSpan(name, context, parent_id, start, duration, attempt, error))
