"""Reuse the summary of an unchanged beginning.

A conversation, a log or a list of events grows at its end and is summarised again after each
addition. If summaries can be combined, only the new end has to be processed. Whether the
beginning is still the same is decided by a digest of its items, not by trust.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable, Sequence
from concurrent.futures import Executor, Future
from typing import Generic, TypeVar

T = TypeVar("T")
S = TypeVar("S")


class PrefixSummary(Generic[T, S]):
    """Remembers the summaries of up to ``max_prefixes`` beginnings.

    The contract: for every way to cut a sequence into ``a`` and ``b``,
    ``combine(summarise(a), summarise(b)) == summarise(a + b)``. From this follows that ``combine``
    is associative. Sums, counts, maxima and unions keep it; an average does not, but a pair of sum
    and count does. ``combine`` must return a new value and leave its arguments as they are,
    because they are used again. :meth:`check` tests the contract on an example.

    ``encode(item)`` returns the bytes that identify an item; two items with equal bytes count as
    the same. Thread-safe; the functions run outside the lock.
    """

    def __init__(
        self,
        summarise: Callable[[Sequence[T]], S],
        combine: Callable[[S, S], S],
        *,
        encode: Callable[[T], bytes],
        max_prefixes: int = 128,
    ) -> None:
        if max_prefixes < 1:
            raise ValueError("max_prefixes must be at least 1")
        self._summarise = summarise
        self._combine = combine
        self._encode = encode
        self._max_prefixes = max_prefixes
        self._lock = threading.Lock()
        self._known: OrderedDict[bytes, S] = OrderedDict()

    def of(self, items: Sequence[T]) -> S:
        """The summary of ``items``: of the longest known beginning, combined with the rest."""
        items = tuple(items)
        if not items:
            return self._summarise(items)
        digests = self._digests(items)
        known, summary = 0, None
        with self._lock:
            for length in range(len(items), 0, -1):
                if digests[length - 1] in self._known:
                    known, summary = length, self._known[digests[length - 1]]
                    self._known.move_to_end(digests[length - 1])
                    break
        if known == len(items):
            return summary  # type: ignore[return-value]
        result = self._summarise(items[known:])
        if known:
            result = self._combine(summary, result)  # type: ignore[arg-type]
        with self._lock:
            self._known[digests[-1]] = result
            self._known.move_to_end(digests[-1])
            if len(self._known) > self._max_prefixes:
                self._known.popitem(last=False)
        return result

    def prepare(self, items: Sequence[T], executor: Executor) -> Future[S]:
        """Summarise ``items`` in ``executor``, so that a later :meth:`of` finds the result.

        The items are copied now, so the caller may go on adding to its list. The returned future
        reports a failure; nothing else depends on it.
        """
        return executor.submit(self.of, tuple(items))

    def check(self, items: Sequence[T]) -> None:
        """Raise :class:`ValueError` if the contract does not hold for one of the cuts of
        ``items``. For tests: it summarises them many times."""
        items = tuple(items)
        whole = self._summarise(items)
        for cut in range(1, len(items)):
            parts = self._summarise(items[:cut]), self._summarise(items[cut:])
            if self._combine(*parts) != whole:
                raise ValueError(f"cut after {cut} items, the parts do not combine to the whole")

    def _digests(self, items: tuple[T, ...]) -> list[bytes]:
        """One digest for each beginning, in a single walk."""
        running, digests = hashlib.sha256(), []
        for item in items:
            data = self._encode(item)
            running.update(b"%d:" % len(data))
            running.update(data)
            digests.append(running.copy().digest())
        return digests
