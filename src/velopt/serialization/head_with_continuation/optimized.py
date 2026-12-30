"""Several results in one response of limited size: cut the largest, and let the reader go on.

A single large result can fill a whole response and push out all the others. Cutting it without a
word hides that something is missing. Here only the largest results are cut, each cut says how large
the whole is, and a handle leads to the rest for as long as the conversation lasts.
"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from types import TracebackType

#: Bytes of the longest character in UTF-8. With this much room an excerpt always gets further.
_CHARACTER = 4


class UnknownHandle(LookupError):
    """The handle was not given out here, was changed, or its conversation is over."""


@dataclass(frozen=True)
class Excerpt:
    """A piece of a result. Positions and ``size``, the size of the whole, are in UTF-8 bytes.

    ``str(excerpt)`` is the text with a note about what is missing, if anything is. ``handle`` leads
    to what follows. If it is ``None`` although ``end < size``, the rest was not kept.
    """

    text: str
    start: int
    end: int
    size: int
    handle: str | None = None

    @property
    def complete(self) -> bool:
        return self.start == 0 and self.end == self.size

    def __str__(self) -> str:
        return self.text if self.complete else self.text + self.note()

    def note(self) -> str:
        after = "end" if self.end == self.size else f"read on with {self.handle}"
        if self.handle is None and self.end < self.size:
            after = "the rest was not kept"
        return f"\n[bytes {self.start} to {self.end} of {self.size}; {after}]"


@dataclass(frozen=True)
class _Rest:
    begin: int
    body: bytes
    size: int


class Continuations:
    """The cut results of one conversation, request or session.

    At most ``max_stored`` bytes are kept in memory. What is kept stays until :meth:`close`; nothing
    is thrown out to make room, because a handle that was given out must keep its promise. When
    there is no room, a result is cut without a handle, and its note says so.

    Handles cannot be guessed and mean nothing to another object. Thread-safe.
    """

    def __init__(self, *, max_stored: int = 8 * 1024 * 1024) -> None:
        if max_stored < 0:
            raise ValueError("max_stored must not be negative")
        self.max_stored = max_stored
        self.stored = 0
        self._rests: dict[str, _Rest] = {}
        self._closed = False
        self._lock = threading.Lock()

    def fit(self, results: Sequence[str], budget: int) -> list[Excerpt]:
        """One excerpt per result, in order; as strings they take at most ``budget`` bytes in all.

        Results are cut from the largest down, all to the same size. Whatever is not larger than
        that is passed on as it is. ``ValueError`` if the budget is too small to show at least one
        character and the note of every result that must be cut.
        """
        bodies = [text.encode("utf-8", "surrogatepass") for text in results]
        level = _level([len(body) for body in bodies], budget)
        cuts = {  # all of them first: if the budget is too small, nothing has been kept yet
            number: _excerpt(secrets.token_urlsafe(9), _Rest(0, body, len(body)), 0, level)
            for number, body in enumerate(bodies)
            if len(body) > level
        }
        return [
            self._keep(cuts[number], bodies[number])
            if number in cuts
            else Excerpt(text, 0, len(bodies[number]), len(bodies[number]))
            for number, text in enumerate(results)
        ]

    def read(self, handle: str, budget: int) -> Excerpt:
        """What follows at ``handle``; as a string it has at most ``budget`` bytes.

        A handle can be read any number of times. Raises :class:`UnknownHandle` for one that is not
        exactly as it was given out, and ``ValueError`` if the budget is too small to get further.
        """
        token, _, place = handle.rpartition(".")
        rest = self._rests.get(token)
        start = int(place) if place.isascii() and place.isdigit() and len(place) < 20 else -1
        if rest is None or handle != f"{token}.{start}" or not rest.begin <= start < rest.size:
            raise UnknownHandle(f"nothing can be read with {handle[:80]!r}")
        if _inside_character(rest.body, start - rest.begin):
            raise UnknownHandle(f"nothing begins at {handle[:80]!r}")
        return _excerpt(token, rest, start, budget)

    def _keep(self, excerpt: Excerpt, body: bytes) -> Excerpt:
        rest = body[excerpt.end :]
        token = (excerpt.handle or "").rpartition(".")[0]
        with self._lock:
            if self._closed:
                raise RuntimeError("the continuations are closed")
            if self.stored + len(rest) > self.max_stored:
                return Excerpt(excerpt.text, 0, excerpt.end, excerpt.size)
            self.stored += len(rest)
            self._rests[token] = _Rest(excerpt.end, rest, excerpt.size)
        return excerpt

    def close(self) -> None:
        """End the conversation: every handle becomes unknown and the memory is free."""
        with self._lock:
            self._closed = True
            self._rests = {}
            self.stored = 0

    def __enter__(self) -> Continuations:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()


def _level(sizes: Sequence[int], budget: int) -> int:
    """The size to which the largest have to be cut so that all together fit into the budget."""
    left, count = budget, len(sizes)
    for size in sorted(sizes):
        if size > left // count:
            return left // count
        left -= size
        count -= 1
    return max(sizes, default=0)


def _inside_character(body: bytes, place: int) -> bool:
    return place < len(body) and body[place] & 0xC0 == 0x80


def _excerpt(token: str, rest: _Rest, start: int, budget: int) -> Excerpt:
    """As much from ``start`` on as fits into ``budget`` together with its note."""
    first, size = start - rest.begin, rest.size
    last = Excerpt("", start, size, size)
    if size - start + len(last.note()) <= budget:
        return Excerpt(_text(rest.body[first:]), start, size, size)
    # The note is longest for the largest numbers, so that one is reserved.
    room = budget - len(Excerpt("", start, size - 1, size, f"{token}.{size - 1}").note())
    if room < _CHARACTER:
        raise ValueError(f"{budget} bytes are too few for an excerpt with its note")
    end = first + room
    while _inside_character(rest.body, end):
        end -= 1
    stop = rest.begin + end
    return Excerpt(_text(rest.body[first:end]), start, stop, size, f"{token}.{stop}")


def _text(body: bytes) -> str:
    return body.decode("utf-8", "surrogatepass")
