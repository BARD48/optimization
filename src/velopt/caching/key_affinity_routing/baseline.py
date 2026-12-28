"""The usual way: one replica after the other, whatever the key."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from itertools import count

from velopt.caching.key_affinity_routing.optimized import NoReplica, Route


class RoundRobin:
    def __init__(self, replicas: Iterable[str]) -> None:
        self._replicas = list(replicas)
        self._turn = count()

    @contextmanager
    def route(self, key: str | bytes) -> Iterator[Route]:
        if not self._replicas:
            raise NoReplica("no replica to route to")
        yield Route(self._replicas[next(self._turn) % len(self._replicas)], False)
