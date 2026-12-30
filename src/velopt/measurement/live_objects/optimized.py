"""Count the objects that are alive by asking them, not by adding up opens and closes.

A counter that goes up in one place and down in another drifts as soon as an object is dropped on
a path that nobody thought of. A weak reference notices the end of the object itself.
"""

from __future__ import annotations

import weakref
from functools import partial
from typing import Any, Generic, TypeVar

T = TypeVar("T")


def _forget(gauge: weakref.ref[LiveGauge[Any]], key: int, reference: weakref.ref[Any]) -> None:
    """Runs when a tracked object ends."""
    owner = gauge()
    if owner is not None and owner._references.get(key) is reference:
        owner._references.pop(key, None)


class LiveGauge(Generic[T]):
    """Knows which of the objects given to :meth:`track` still exist.

    The objects live no longer than without the gauge. It may be used from several threads.
    """

    # The collector may end objects, and so call _forget, in the middle of any method here. A lock
    # could then wait for itself. Every method takes single steps on the dictionary instead.

    def __init__(self) -> None:
        self._references: dict[int, weakref.ref[T]] = {}
        self._self = weakref.ref(self)

    def track(self, item: T) -> T:
        """Count ``item`` from now until it ends. Returns it. A second time changes nothing."""
        key = id(item)
        known = self._references.get(key)
        if known is None or known() is not item:
            try:
                reference = weakref.ref(item, partial(_forget, self._self, key))
            except TypeError:
                raise TypeError(
                    f"{type(item).__name__} objects cannot be referenced weakly; "
                    "a class with __slots__ has to list '__weakref__'"
                ) from None
            self._references[key] = reference
        return item

    @property
    def count(self) -> int:
        """Objects that exist now. Cycles count until the garbage collector has found them."""
        return len(self._references)

    def alive(self) -> list[T]:
        """The objects themselves, oldest first. Keep the list only while you look at it."""
        found = (reference() for reference in self._references.copy().values())
        return [item for item in found if item is not None]
