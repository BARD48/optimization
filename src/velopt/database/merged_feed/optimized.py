"""Page through records of several tables or services as one list ordered by time.

No single query can join them. An offset makes every page read all sources from the start, and one
shared position cannot say how far each source has been shown when one of them was silent. So the
continuation token holds, for each source, the time and key of the last of its entries that was
really shown. A page asks every source for the rows after its own place, merges the sorted answers
and moves only the places of what it shows. What was read and not shown is read again.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from heapq import merge
from itertools import islice
from typing import Any

#: Time and key of an entry; a source continues after it.
Position = tuple[Any, Any]
_MOST_TOKEN = 100_000  # characters


class SourceUnavailable(Exception):
    """A source cannot answer now. The feed goes on without it and says so."""


class FeedTokenError(ValueError):
    """The token is damaged, or was made for another filter, direction or set of sources."""


@dataclass(frozen=True)
class FeedEntry:
    source: str
    time: Any
    key: Any
    value: Any


def _always(filters: Mapping[str, Any]) -> bool:
    return True


@dataclass(frozen=True)
class FeedSource:
    """One table or service.

    ``fetch(filters, after, limit, descending)`` returns at most ``limit`` rows
    ``(time, key, value)`` that pass the filters and lie strictly after ``after`` (a
    ``(time, key)`` pair, or ``None`` for the beginning), sorted by time and then key, both from
    high to low if ``descending``. ``key`` is unique within the source.

    ``matches(filters)`` says whether the source can have anything at all; if not, it is not asked.
    """

    fetch: Callable[[Mapping[str, Any], Position | None, int, bool], Iterable[tuple[Any, Any, Any]]]
    matches: Callable[[Mapping[str, Any]], bool] = _always


@dataclass(frozen=True)
class FeedPage:
    """``next`` continues the list, ``None`` at its end. ``missing`` names unavailable sources."""

    entries: list[FeedEntry]
    next: str | None
    missing: tuple[str, ...]

    @property
    def complete(self) -> bool:
        """``False``: entries of the ``missing`` sources may belong on this page."""
        return not self.missing


def _scalar(value: Any) -> bool:
    """A time or key that survives the token unchanged."""
    if isinstance(value, float):
        return value - value == 0  # not infinite, not NaN
    return isinstance(value, int | str) and not isinstance(value, bool)


class MergedFeed:
    """The sources as one list in the order (time, source name, key), newest first by default.

    Times of all sources must be comparable with each other, for instance all numbers or all text
    of one format, and keys within one source. Both are ``int``, finite ``float`` or ``str``.

    An entry that is there during the whole walk and keeps its time comes exactly once. One that
    is written during the walk is shown if it lies after the place of its source, also if that
    puts it above entries shown before; if it lies before that place, it is not shown. A source
    that has shown nothing yet has no place: whatever it holds is still to come.

    No state is kept: one instance serves any number of readers, as far as the sources do.
    """

    def __init__(self, sources: Mapping[str, FeedSource], *, descending: bool = True) -> None:
        if not sources or not all(isinstance(name, str) for name in sources):
            raise ValueError("at least one source with a text as its name is needed")
        self._sources = dict(sources)
        self._descending = descending

    def page(
        self,
        filters: Mapping[str, Any] | None = None,
        *,
        size: int,
        token: str | None = None,
    ) -> FeedPage:
        """The next ``size`` entries after ``token``, or the first ones without it.

        Each source is asked once, for at most ``size + 1`` rows; the extra one tells whether
        there is more. A source that raises :class:`SourceUnavailable` or ``OSError`` is listed in
        ``missing`` and keeps its place; other errors are passed on.

        Raises :class:`FeedTokenError` for a token that is damaged or belongs to other filters,
        ``ValueError`` for a ``size`` below 1, filters that are not JSON, or a source whose rows
        are not as :class:`FeedSource` describes them.
        """
        if size < 1:
            raise ValueError("size must be at least 1")
        filters = dict(filters or {})
        listing = self._listing(filters)
        places = {} if token is None else self._read_token(token, listing)

        streams, missing = [], []
        for name, source in self._sources.items():
            if not source.matches(filters):
                continue
            place = places.get(name)
            try:
                rows = list(
                    islice(source.fetch(filters, place, size + 1, self._descending), size + 2)
                )
            except (SourceUnavailable, OSError):
                missing.append(name)
                continue
            streams.append(self._checked(name, rows, place, size + 1))

        ordered = merge(*streams, key=lambda e: (e.time, e.source, e.key), reverse=self._descending)
        entries = list(islice(ordered, size))
        for entry in entries:
            places[entry.source] = (entry.time, entry.key)
        more = sum(map(len, streams)) > len(entries) or bool(missing)
        return FeedPage(
            entries, self._write_token(places, listing) if more else None, tuple(sorted(missing))
        )

    def _checked(
        self, name: str, rows: list[Any], place: Position | None, limit: int
    ) -> list[FeedEntry]:
        """A source that ignores the place or the order would repeat or lose entries silently."""
        if len(rows) > limit:
            raise ValueError(f"source {name!r} returned more than {limit} rows")
        entries, previous = [], place
        for time, key, value in rows:
            if not (_scalar(time) and _scalar(key)):
                raise ValueError(f"source {name!r}: time and key must be numbers or text")
            if previous is not None:
                here = (time, key)
                after = here < previous if self._descending else here > previous
                if not after:
                    raise ValueError(f"source {name!r}: rows are not in order after its place")
            previous = (time, key)
            entries.append(FeedEntry(name, time, key, value))
        return entries

    def _listing(self, filters: dict[str, Any]) -> str:
        if not all(isinstance(name, str) for name in filters):
            raise ValueError("the names of filters must be text")
        try:
            text = json.dumps(
                [filters, sorted(self._sources), self._descending],
                sort_keys=True,
                allow_nan=False,
            )
        except TypeError:
            raise ValueError("filters must be values that JSON can write") from None
        return sha256(text.encode()).hexdigest()[:32]

    def _write_token(self, places: Mapping[str, Position], listing: str) -> str:
        text = json.dumps({"of": listing, "at": places}, sort_keys=True)
        return base64.urlsafe_b64encode(text.encode()).decode()

    def _read_token(self, token: str, listing: str) -> dict[str, Position]:
        unreadable = FeedTokenError("the token cannot be read")
        if len(token) > _MOST_TOKEN:
            raise unreadable
        try:
            body = json.loads(base64.b64decode(token, b"-_", validate=True))
        except (binascii.Error, ValueError, RecursionError):
            raise unreadable from None
        if not isinstance(body, dict) or set(body) != {"of", "at"}:
            raise unreadable
        if body["of"] != listing:
            raise FeedTokenError("the token belongs to another filter or set of sources")
        places = body["at"]
        if not isinstance(places, dict) or not all(
            name in self._sources
            and isinstance(place, list)
            and len(place) == 2
            and all(map(_scalar, place))
            for name, place in places.items()
        ):
            raise unreadable
        return {name: (place[0], place[1]) for name, place in places.items()}
