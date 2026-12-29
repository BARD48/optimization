"""Stop exploring a family of addresses where nothing new comes any more.

During an exploration some family (a search with free parameters, a calendar, a sorting of a list)
returns the same few contents under ever new names. A fixed quota for each family either wastes
much on such a family or cuts a rich one. Here each family is watched: how many of the latest
fetched items had contents not seen before. When too few had, the family is closed, and now and
then a probe asks whether that is still true.
"""

from __future__ import annotations

import re
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import blake2b
from threading import Lock
from urllib.parse import parse_qsl, urlsplit

_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_HEX = re.compile(r"(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{12,}")
_DIGITS = re.compile(r"\d+")


def _shape(address: str) -> str:
    """Identifiers and numbers in the path replaced, query values and the fragment dropped."""
    try:
        parts = urlsplit(address)
    except ValueError:
        return _DIGITS.sub("{n}", address)
    segments = [
        "{id}" if _UUID.fullmatch(s) or _HEX.fullmatch(s) else _DIGITS.sub("{n}", s)
        for s in parts.path.split("/")
    ]
    names = sorted({name for name, _ in parse_qsl(parts.query, keep_blank_values=True)})
    query = "?" + "&".join(_DIGITS.sub("{n}", name) for name in names) if names else ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{'/'.join(segments)}{query}"


@dataclass(frozen=True)
class YieldVerdict:
    """Whether to fetch. ``probe`` is true for an item let through although its shape is closed.
    Give the verdict back to :meth:`DistinctYield.record` with what was fetched."""

    allowed: bool
    shape: str
    probe: bool = False


@dataclass
class _Family:
    seen: set[bytes] = field(default_factory=set)
    recent: deque[bool] = field(default_factory=deque)
    fetched: int = 0
    closed: bool = False
    refused: int = 0
    probed_at: float = 0.0


class DistinctYield:
    """``admit(address)`` before fetching, ``record(verdict, content)`` after.

    A shape is closed once ``min_samples`` of it were recorded and the share of contents not seen
    before among the last ``window`` is below ``min_new_share``. While closed, every
    ``probe_every``-th request is let through, and one after ``probe_after`` seconds since the last
    probe if that is given. A probe with new content opens the shape, and it needs ``window`` new
    results to close again. Results that were admitted before it closed still count; they open it
    if the share is high enough again.

    At most ``max_shapes`` shapes are watched; items of later shapes are always admitted. At most
    ``max_digests`` contents are remembered for a shape; later unknown ones count as new. Both
    bounds err towards fetching, never towards losing content. Thread-safe; ``shape`` must be
    deterministic and thread-safe itself.
    """

    def __init__(
        self,
        *,
        window: int = 50,
        min_samples: int = 100,
        min_new_share: float = 0.05,
        probe_every: int = 100,
        probe_after: float | None = None,
        max_shapes: int = 1_000,
        max_digests: int = 2_000,
        shape: Callable[[str], str] = _shape,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not 1 <= window <= min_samples:
            raise ValueError("1 <= window <= min_samples must hold")
        if not 0 < min_new_share <= 1:
            raise ValueError("min_new_share must be above 0 and at most 1")
        if min(probe_every, max_shapes, max_digests) < 1:
            raise ValueError("probe_every, max_shapes and max_digests must be at least 1")
        if probe_after is not None and not probe_after > 0:
            raise ValueError("probe_after must be above 0")
        self._window, self._min_samples, self._share = window, min_samples, min_new_share
        self._probe_every, self._probe_after = probe_every, probe_after
        self._max_shapes, self._max_digests = max_shapes, max_digests
        self._shape, self._clock = shape, clock
        self._families: dict[str, _Family] = {}
        self._lock = Lock()

    @property
    def shapes(self) -> int:
        return len(self._families)

    def closed(self) -> list[str]:
        """The shapes that are closed now."""
        with self._lock:
            return [name for name, family in self._families.items() if family.closed]

    def distinct(self, shape: str) -> int:
        """How many different contents are remembered for ``shape``."""
        with self._lock:
            family = self._families.get(shape)
            return 0 if family is None else len(family.seen)

    def admit(self, address: str) -> YieldVerdict:
        """Say whether to fetch ``address``."""
        shape = self._shape(address)
        with self._lock:
            family = self._families.get(shape)
            if family is None or not family.closed:
                return YieldVerdict(True, shape)
            family.refused += 1
            due = family.refused >= self._probe_every or (
                self._probe_after is not None
                and self._clock() - family.probed_at >= self._probe_after
            )
            if not due:
                return YieldVerdict(False, shape)
            family.refused, family.probed_at = 0, self._clock()
            return YieldVerdict(True, shape, probe=True)

    def record(self, verdict: YieldVerdict, content: bytes) -> bool:
        """Count what an admitted item held. Returns whether its content was new for the shape.

        ``content`` may be the content itself or a digest of it, as long as equal contents give
        equal bytes. Do not record items that could not be fetched.
        """
        digest = blake2b(content, digest_size=16).digest()
        with self._lock:
            family = self._families.get(verdict.shape)
            if family is None:
                if len(self._families) >= self._max_shapes:
                    return True
                family = self._families[verdict.shape] = _Family(recent=deque(maxlen=self._window))
            new = digest not in family.seen
            if new and len(family.seen) < self._max_digests:
                family.seen.add(digest)
            family.fetched += 1
            if verdict.probe and new and family.closed:
                family.closed = False
                family.recent.clear()
            family.recent.append(new)
            if len(family.recent) == self._window and family.fetched >= self._min_samples:
                poor = sum(family.recent) < self._share * self._window
                if poor and not family.closed:
                    family.refused, family.probed_at = 0, self._clock()
                family.closed = poor
            return new
