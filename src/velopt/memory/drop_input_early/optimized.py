"""A holder whose content can be taken out, so that nobody keeps it by accident.

An object lives as long as any reference to it. While a function waits for a slow service, its
own variables, those of its callers and the attributes of a request object still refer to the
input, although only a small part of it is needed any more. If all of them hold a
:class:`Handoff` instead, taking the value out empties every one of them at once.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, TypeVar

T = TypeVar("T")

_NOTHING: Any = object()


class AlreadyTaken(RuntimeError):
    """The value was handed over before, and there is no way to load it again."""


class Handoff(Generic[T]):
    """Holds a value until somebody takes it.

    Use the value where it is taken, without giving it a name that outlives the work::

        small = extract(payload.take())  # the large value dies when extract returns
        answer = await service(small)

    ``reload`` is for retries: once the value is gone, ``take`` calls it for a new one. With
    ``reload`` alone nothing is loaded before the first ``take``.

    Several threads may call ``take``; exactly one of them gets the value.
    """

    __slots__ = ("_held", "_reload")

    def __init__(self, value: T = _NOTHING, *, reload: Callable[[], T] | None = None) -> None:
        if value is _NOTHING and reload is None:
            raise ValueError("a handoff needs a value or a way to load it")
        self._held: list[T] = [] if value is _NOTHING else [value]
        self._reload = reload

    @property
    def holding(self) -> bool:
        """Whether the value is still in here."""
        return bool(self._held)

    def take(self) -> T:
        """Return the value and forget it.

        Afterwards the value is loaded again if ``reload`` was given; an error of the loader
        passes through. Otherwise :class:`AlreadyTaken` is raised.
        """
        try:
            return self._held.pop()
        except IndexError:
            if self._reload is None:
                raise AlreadyTaken(
                    "the value was taken before and cannot be loaded again"
                ) from None
        return self._reload()
