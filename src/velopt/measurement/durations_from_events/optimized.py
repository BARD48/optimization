"""Derive durations from stored events, where a timer in memory would have been lost.

A timer dies with its process, and cannot measure what one process starts and another one ends.
The log of events survives both. Reading it is less tidy than a timer: ends are missing, starts
come twice, and clocks step back. None of this is left out here. Each such case comes out with a
name of its own, because dropping them quietly makes the remaining figures look too good.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable, Iterable, Iterator
from typing import Literal, NamedTuple


class LifeEvent(NamedTuple):
    """``key`` started or ended ``at`` this time, in seconds of a clock that all processes share.

    Any hashable key will do. A tuple such as ``("job 7", "parse")`` names a part of a job.
    """

    key: Hashable
    kind: Literal["start", "end"]
    at: float


class EventSpan(NamedTuple):
    """What became of one start, or of an end without one.

    ``done``: ``seconds`` from start to end. ``backwards``: the end is before the start, and
    ``seconds`` is negative: the clock stepped back or the clocks of two machines differ.
    ``open``: no end so far, ``seconds`` is the age. ``restarted``: the key started again before it
    ended; what the first attempt took is unknown. ``unstarted``: an end without a start before it,
    or a second end. ``dropped``: too many were open, and this was the oldest. ``duplicate``: the
    same event was stored twice.
    """

    key: Hashable
    outcome: Literal["done", "backwards", "open", "restarted", "unstarted", "dropped", "duplicate"]
    start: float | None
    end: float | None
    seconds: float | None


def pair_events(
    events: Iterable[LifeEvent | tuple[Hashable, str, float]],
    *,
    now: float | None = None,
    max_open: int = 100_000,
) -> Iterator[EventSpan]:
    """Yield a span as soon as it is known, and at last the open ones in the order of their starts.

    ``events`` are read once, in the order in which they were stored; sort them by their number
    first if several sources were merged. ``now`` is the time for the age of open spans, by the
    same clock; without it the latest time in the events is used. At most ``max_open`` starts are
    remembered. ``ValueError`` for an unknown kind or a time that is not a number.
    """
    if max_open < 1:
        raise ValueError("max_open must be at least 1")
    return _pair(events, now, max_open)


def _pair(
    events: Iterable[LifeEvent | tuple[Hashable, str, float]], now: float | None, max_open: int
) -> Iterator[EventSpan]:
    started: OrderedDict[Hashable, float] = OrderedDict()
    latest: float | None = None
    for key, kind, at in events:
        if at != at:
            raise ValueError(f"the time of {key!r} is not a number")
        latest = at if latest is None else max(latest, at)
        start = started.get(key)
        if kind == "start":
            if start == at:
                yield EventSpan(key, "duplicate", at, None, None)
                continue
            if start is not None:
                yield EventSpan(key, "restarted", start, None, None)
                del started[key]  # so that it moves to the end of the order
            elif len(started) >= max_open:
                oldest, since = started.popitem(last=False)
                yield EventSpan(oldest, "dropped", since, None, None)
            started[key] = at
        elif kind == "end":
            if start is None:
                yield EventSpan(key, "unstarted", None, at, None)
                continue
            del started[key]
            yield EventSpan(key, "done" if at >= start else "backwards", start, at, at - start)
        else:
            raise ValueError(f"kind must be start or end, not {kind!r}")
    for key, start in started.items():
        until = latest if now is None else now
        yield EventSpan(key, "open", start, None, None if until is None else until - start)
