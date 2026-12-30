"""Try the cheap fetcher first, the full one only when the result is incomplete.

Two ways lead to the same content: a plain request, and something that costs a hundred times more,
such as a browser that runs the page's scripts. Most pages need only the first. A test of the
result tells which ones do not, and remembering that per site saves the attempt next time.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar
from urllib.parse import urlsplit

T = TypeVar("T")


@dataclass(frozen=True)
class Escalated(Generic[T]):
    """``complete`` is what the test said about ``content``; ``by_full`` which fetcher made it."""

    content: T
    complete: bool
    by_full: bool


def site_of(url: str) -> str:
    """The host and port, in lower case."""
    return urlsplit(url).netloc.rpartition("@")[2].lower()


@dataclass
class _Site:
    failures: int
    expires: float


class EscalatingFetcher(Generic[T]):
    """Fetches with ``cheap``, tests with ``is_complete``, and falls back to ``full``.

    ``is_complete(url, content)`` decides whether a result will do. An exception from ``cheap``
    counts as incomplete; one from ``full`` is passed on. What ``full`` returns is the result,
    complete or not, because there is nothing after it.

    When ``cheap`` failed ``after_failures`` times in a row on a site and ``full`` helped each
    time, that site goes straight to ``full`` for ``remember`` seconds; then ``cheap`` gets
    another chance. At most ``max_sites`` sites are remembered. Safe for threads if the three
    functions are; no lock is held while they run.
    """

    def __init__(
        self,
        cheap: Callable[[str], T],
        full: Callable[[str], T],
        is_complete: Callable[[str, T], bool],
        *,
        after_failures: int = 2,
        remember: float = 3600.0,
        max_sites: int = 1000,
        site: Callable[[str], str] = site_of,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if after_failures < 1 or remember < 0 or max_sites < 1:
            raise ValueError("after_failures and max_sites >= 1 and remember >= 0 are needed")
        self._cheap, self._full, self._is_complete = cheap, full, is_complete
        self._after, self._remember, self._max_sites = after_failures, remember, max_sites
        self._site, self._clock = site, clock
        self._sites: OrderedDict[str, _Site] = OrderedDict()
        self._lock = threading.Lock()

    def fetch(self, url: str) -> Escalated[T]:
        """Return the content of ``url`` from the cheapest fetcher that delivers it whole."""
        site = self._site(url)
        tried = not self._needs_full(site)
        if tried:
            with contextlib.suppress(Exception):  # whatever goes wrong, ``full`` may still do it
                content = self._cheap(url)
                if self._is_complete(url, content):
                    self._learn(site, failed=False)
                    return Escalated(content, complete=True, by_full=False)
        content = self._full(url)
        complete = self._is_complete(url, content)
        if tried and complete:  # otherwise the page is to blame, not the cheap fetcher
            self._learn(site, failed=True)
        return Escalated(content, complete, by_full=True)

    def _needs_full(self, site: str) -> bool:
        with self._lock:
            known = self._sites.get(site)
            if known is None:
                return False
            if known.expires <= self._clock():
                del self._sites[site]
                return False
            return known.failures >= self._after

    def _learn(self, site: str, *, failed: bool) -> None:
        with self._lock:
            known = self._sites.pop(site, None)
            if failed:
                count = known.failures + 1 if known else 1
                self._sites[site] = _Site(count, self._clock() + self._remember)
                if len(self._sites) > self._max_sites:
                    self._sites.popitem(last=False)
