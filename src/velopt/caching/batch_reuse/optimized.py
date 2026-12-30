"""Send only the unknown, different items of a batch to an expensive function.

A function that takes a whole batch is usually called with all of it, although many items were
computed before and some appear twice. Here known items come from a store, the others are computed
in one call, and the results are put back into the order of the input.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import Any, Protocol, TypeVar

T = TypeVar("T")
V = TypeVar("V")


class Store(Protocol):
    """What is needed of the store: a dictionary has it, and so do most caches."""

    def get(self, key: Any, default: Any = None, /) -> Any: ...

    def __setitem__(self, key: Any, value: Any, /) -> None: ...


_MISSING = object()


def compute_missing(
    items: Iterable[T],
    compute: Callable[[list[T]], Sequence[V]],
    *,
    store: Store,
    key: Callable[[T], Hashable],
) -> list[V]:
    """One result for each of ``items``, in their order.

    ``key(item)`` must name everything the result depends on, usually a digest of the content and
    the name of the model or version that computes it. ``compute`` gets the first item of each
    unknown key, in the order of the input, and must return exactly one result for each; it is not
    called at all if nothing is missing. If it raises, or returns another number of results (a
    :class:`ValueError`), nothing is stored.

    ``None`` is a result like any other. As thread-safe as ``store``; two calls that miss the same
    item at the same time both compute it.
    """
    keys: list[Hashable] = []
    results: dict[Hashable, V] = {}  # so that an entry the store drops meanwhile is not lost
    missing: dict[Hashable, T] = {}
    for item in items:
        name = key(item)
        keys.append(name)
        if name in results or name in missing:
            continue
        found = store.get(name, _MISSING)
        if found is _MISSING:
            missing[name] = item
        else:
            results[name] = found
    if missing:
        computed = compute(list(missing.values()))
        if len(computed) != len(missing):
            raise ValueError(f"{len(missing)} items were given, {len(computed)} results came back")
        fresh = dict(zip(missing, computed, strict=True))
        for name, value in fresh.items():
            store[name] = value
        results.update(fresh)
    return [results[name] for name in keys]
