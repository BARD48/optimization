"""Ask the server whether a page changed, and download it only if it did.

A server that sends ``ETag`` or ``Last-Modified`` can answer "304 Not Modified" in a few bytes
instead of sending the same page again. When it sends neither, the page has to travel, but a
digest still tells whether the work that follows can be skipped.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import dataclass
from email.message import Message
from typing import Protocol


class FetchError(Exception):
    """The server answered with something other than the content or "not modified"."""

    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"{url}: status {status}")
        self.status = status


class HttpAnswer(Protocol):
    @property
    def status(self) -> int: ...
    @property
    def headers(self) -> Mapping[str, str] | Message[str, str]: ...
    @property
    def body(self) -> bytes: ...


@dataclass(frozen=True)
class Fetched:
    """``changed`` is true for the first visit and whenever the content differs from the last.

    ``received`` counts the body bytes that travelled for this call.
    """

    body: bytes
    changed: bool
    received: int


@dataclass(frozen=True)
class _Known:
    digest: str
    etag: str | None
    modified: str | None

    def conditions(self) -> dict[str, str]:
        asked = {"If-None-Match": self.etag, "If-Modified-Since": self.modified}
        return {name: value for name, value in asked.items() if value}


class ConditionalFetcher:
    """Fetches addresses again and again, at the price of a header when nothing changed.

    ``send(url, headers)`` makes one GET request with these extra headers and returns an object
    with ``status``, ``headers`` and ``body``. ``bodies`` holds the last content of each address;
    pass a mapping of your own to keep it elsewhere, for example on disk. It may lose entries at
    any time: the page is then fetched in full. At most ``max_entries`` addresses are remembered,
    the least recently used goes first.

    Safe for threads if ``send`` and ``bodies`` are. No lock is held while a request runs.
    """

    def __init__(
        self,
        send: Callable[[str, Mapping[str, str]], HttpAnswer],
        *,
        bodies: MutableMapping[str, bytes] | None = None,
        max_entries: int = 1000,
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._send = send
        self._bodies: MutableMapping[str, bytes] = {} if bodies is None else bodies
        self._max_entries = max_entries
        self._known: OrderedDict[str, _Known] = OrderedDict()
        self._lock = threading.Lock()

    def fetch(self, url: str) -> Fetched:
        """Return the current content of ``url``. Raises :class:`FetchError` for other statuses."""
        with self._lock:
            known = self._known.get(url)
        conditions = known.conditions() if known else {}
        answer = self._send(url, conditions)
        if answer.status == 304:
            body = self._confirmed(url, known, answer) if conditions else None
            if body is not None:
                return Fetched(body, changed=False, received=0)
            # The content is gone here, or the answer speaks of another one: ask without condition.
            answer = self._send(url, {})
        if answer.status != 200:
            raise FetchError(url, answer.status)
        return self._remember(url, answer)

    def _confirmed(self, url: str, known: _Known | None, answer: HttpAnswer) -> bytes | None:
        """The stored content, if it is still here and is what the 304 speaks of."""
        tag = _header(answer, "etag")
        if known is None or (tag and known.etag and _opaque(tag) != _opaque(known.etag)):
            return None
        with self._lock:
            if self._known.get(url) is not known:
                return None  # another thread stored something newer meanwhile
            body = self._bodies.get(url)
            if body is not None:
                self._known.move_to_end(url)
        return body

    def _remember(self, url: str, answer: HttpAnswer) -> Fetched:
        body = answer.body
        new = _Known(
            hashlib.sha256(body).hexdigest(),
            _header(answer, "etag"),
            _header(answer, "last-modified"),
        )
        keep = "no-store" not in (_header(answer, "cache-control") or "").lower()
        with self._lock:
            old = self._known.pop(url, None)
            if keep:
                self._known[url] = new
                self._bodies[url] = body
                if len(self._known) > self._max_entries:
                    self._bodies.pop(self._known.popitem(last=False)[0], None)
            else:
                self._bodies.pop(url, None)
        return Fetched(body, changed=old is None or old.digest != new.digest, received=len(body))


def _header(answer: HttpAnswer, name: str) -> str | None:
    return next((v for n, v in answer.headers.items() if n.lower() == name), None)


def _opaque(tag: str) -> str:
    """Weak comparison: ``W/"1"`` and ``"1"`` stand for the same content."""
    return tag.strip().removeprefix("W/")
