"""Read the visible text at short intervals and take it once it has stopped changing.

A page that scripts fill says nothing when it is done. A fixed pause is too long for most pages and
too short for some, and a quiet network says little about what is on the screen. So the text itself
is watched: it counts as finished when it is long enough, shows no sign of being busy, and a small
signature of it has been the same for several readings in a row. A hard limit ends the wait.

This is a judgement and not a proof: a page that stops in the middle for longer than the readings
span looks finished.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from hashlib import blake2b


@dataclass(frozen=True)
class Settled:
    """What the wait ended with. Use ``text`` as the finished page only if ``settled``.

    ``text`` is the latest text that could be read, ``""`` if none could. ``readings`` counts the
    calls of the reader, ``seconds`` the time the wait took. ``error`` is what the last reading
    raised, ``None`` if it succeeded.
    """

    text: str
    settled: bool
    readings: int
    seconds: float
    error: Exception | None = None


def _signature(text: str) -> tuple[int, bytes]:
    data = text.encode("utf-8", "surrogatepass")  # text from a page can hold half a character
    return len(text), blake2b(data, digest_size=16).digest()


async def wait_for_settled(
    read: Callable[[], Awaitable[str]],
    *,
    busy: Callable[[str], bool | Awaitable[bool]] | None = None,
    normalise: Callable[[str], str] | None = None,
    min_length: int = 1,
    same: int = 3,
    interval: float = 0.25,
    timeout: float = 10.0,
    max_errors: int = 3,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> Settled:
    """Call ``read`` until its text has settled, or until ``timeout`` seconds have passed.

    The text is settled when ``same`` readings in a row are each at least ``min_length``
    characters long without the space around them, not ``busy``, and have the same length and
    digest after ``normalise``. Readings are at least ``interval`` seconds apart, so a state that
    lasts less than ``(same - 1) * interval`` seconds is never taken. A state that lasts longer
    can be, although more may follow.

    ``busy(text)`` returns, or resolves to, whether the page still shows that it is working.
    ``normalise`` removes parts that change for ever, such as a clock; it affects only the
    comparison, the returned text is as read.

    The limit holds for everything: a reading or a ``busy`` check that is still running then is
    cancelled. No pause reaches beyond the limit, and the result comes back unsettled as soon as
    no further reading can start before it, so up to ``interval`` early.

    An exception from ``read`` or ``busy`` breaks the row of equal readings. After ``max_errors``
    in a row the last one is raised. Exceptions from ``normalise`` are raised at once.
    Cancellation passes through. ``clock`` is that of the running event loop by default.

    Raises ``ValueError`` for ``same`` below 2, ``max_errors`` below 1, a negative
    ``min_length``, or an ``interval`` or ``timeout`` that is not above 0.
    """
    if same < 2 or max_errors < 1 or min_length < 0 or not (interval > 0 and timeout > 0):
        raise ValueError(
            "same >= 2, max_errors >= 1, min_length >= 0 and positive times are needed"
        )
    now = clock if clock is not None else asyncio.get_running_loop().time
    start = now()
    deadline = start + timeout
    text, readings, errors, equal = "", 0, 0, 0
    previous: tuple[int, bytes] | None = None
    error: Exception | None = None

    while True:
        readings += 1
        working = False
        limit = asyncio.timeout(max(0.0, deadline - now()))
        try:
            async with limit:
                current = await read()
                text = current
                if busy is not None:
                    answer = busy(current)
                    working = await answer if inspect.isawaitable(answer) else answer
        except Exception as failure:
            if limit.expired():  # the limit cut it off; that is not a fault of the reader
                break
            errors, equal, previous, error = errors + 1, 0, None, failure
            if errors >= max_errors:
                raise
        else:
            errors, error = 0, None
            if working or len(current.strip()) < min_length:
                equal, previous = 0, None
            else:
                signature = _signature(current if normalise is None else normalise(current))
                equal = equal + 1 if signature == previous else 1
                previous = signature
                if equal >= same:
                    return Settled(current, True, readings, now() - start)
        if deadline - now() <= interval:
            break
        await sleep(interval)

    return Settled(text, False, readings, now() - start, error)
