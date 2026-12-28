"""Route by key with rendezvous hashing, a load bound and a fall-back.

What a replica has in memory for a key (a cache, a parsed model, an open session) helps only if the
next request for that key arrives there. Every replica gets a score for the key from a hash, and
the key goes to the highest score. Adding a replica takes only the keys it now scores highest, and
removing one moves only its own keys. A replica that has more than its share of running requests is
passed over for the next in line, so a popular key cannot swamp one.

Affinity is an optimisation only: any replica must be able to serve any key.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock


class NoReplica(LookupError):
    """There is no replica to route to."""


@dataclass(frozen=True)
class Route:
    """``preferred`` is ``False`` when the first choice was full or excluded."""

    replica: str
    preferred: bool


def _score(replica: str, key: bytes) -> bytes:
    # The length keeps ("ab", "c") apart from ("a", "bc"); hash() differs between processes.
    name = replica.encode("utf-8", "surrogatepass")
    head = len(name).to_bytes(4, "big") + name
    return hashlib.blake2b(head + key, digest_size=8).digest()


class AffinityRouter:
    """``load_factor`` bounds a replica's running requests to that multiple of the average.

    The bound is ``ceil(load_factor * (running + 1) / replicas)``, counted over the replicas that
    are not excluded, so one of them is always below it. Thread-safe.
    """

    def __init__(self, replicas: Iterable[str] = (), *, load_factor: float = 1.25) -> None:
        if not 1 <= load_factor < math.inf:
            raise ValueError("load_factor must be at least 1")
        self._factor = load_factor
        self._lock = Lock()
        self._running: dict[str, int] = {}
        self.set_replicas(replicas)

    def set_replicas(self, replicas: Iterable[str]) -> None:
        """Replace the set of replicas. Running counts of those that stay are kept."""
        with self._lock:
            self._running = {name: self._running.get(name, 0) for name in replicas}

    def running(self) -> dict[str, int]:
        with self._lock:
            return dict(self._running)

    def ranking(self, key: str | bytes) -> list[str]:
        """The replicas in the order of preference for ``key``, loads aside."""
        data = key.encode("utf-8", "surrogatepass") if isinstance(key, str) else bytes(key)
        with self._lock:
            names = list(self._running)
        return sorted(names, key=lambda name: (_score(name, data), name), reverse=True)

    def acquire(self, key: str | bytes, *, exclude: Collection[str] = ()) -> Route:
        """Choose a replica and count a running request there until :meth:`release`.

        ``exclude`` names replicas that failed this request. Raises :class:`NoReplica`.
        """
        order = self.ranking(key)
        with self._lock:
            open_to = [name for name in order if name in self._running and name not in exclude]
            if not open_to:
                raise NoReplica("no replica left to route to")
            total = sum(self._running[name] for name in open_to)
            bound = math.ceil(self._factor * (total + 1) / len(open_to))
            chosen = next(name for name in open_to if self._running[name] < bound)
            self._running[chosen] += 1
        return Route(chosen, chosen == order[0])

    def release(self, route: Route) -> None:
        with self._lock:
            if self._running.get(route.replica, 0) > 0:
                self._running[route.replica] -= 1

    @contextmanager
    def route(self, key: str | bytes, *, exclude: Collection[str] = ()) -> Iterator[Route]:
        """:meth:`acquire` for the length of the block."""
        chosen = self.acquire(key, exclude=exclude)
        try:
            yield chosen
        finally:
            self.release(chosen)
