"""Let work done on behalf of other work keep that work's class.

A bulk job that asks for a summary makes a bulk call, and the follow-up of an urgent request is
urgent. Naming the class at every call gets this wrong sooner or later: the call that forgets it
falls into the default class. Here the class is part of the context. Nested code may lower it, but
raising it takes an explicit word, and a queue or a process border carries it as a short text.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from enum import IntEnum
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


class WorkClass(IntEnum):
    """A larger number is served first."""

    BULK = 0
    NORMAL = 1
    URGENT = 2


DEFAULT_CLASS = WorkClass.NORMAL
_PREFIX = "wc1:"
_current: ContextVar[WorkClass | None] = ContextVar("work_class", default=None)


def current_class() -> WorkClass:
    """The class of the running work, :data:`DEFAULT_CLASS` outside every scope."""
    found = _current.get()
    return DEFAULT_CLASS if found is None else found


@contextmanager
def work_class(wanted: WorkClass, *, override: bool = False) -> Iterator[WorkClass]:
    """Run the block in a class, and give the block the class it really got.

    The outermost scope gets what it asks for. A nested one gets the lower of its own wish and the
    class around it, unless ``override=True``. The former class is back when the block ends, also
    by an exception. Follows ``await`` and new tasks; for new threads see :func:`carry`.
    """
    around = _current.get()
    wanted = WorkClass(wanted)
    got = wanted if override or around is None else min(wanted, around)
    token = _current.set(got)
    try:
        yield got
    finally:
        _current.reset(token)


def pack_class(wanted: WorkClass | None = None) -> str:
    """A short text to store with a queued job or to send to another process."""
    return _PREFIX + (current_class() if wanted is None else WorkClass(wanted)).name.lower()


def unpack_class(text: object) -> WorkClass:
    """The class of a packed text; missing or damaged text gives :data:`DEFAULT_CLASS`.

    The text is not signed. Do not take one from a client that may not choose its class.
    """
    if isinstance(text, str) and text.startswith(_PREFIX):
        name = text[len(_PREFIX) :]
        for member in WorkClass:
            if name == member.name.lower():
                return member
    return DEFAULT_CLASS


def carry(function: Callable[P, R]) -> Callable[P, R]:
    """``function`` bound to the class of this moment, to hand to a thread or a pool.

    A new thread starts outside every scope. Only the class is carried, not the rest of the
    context. ``asyncio.to_thread`` and new tasks copy the context by themselves.
    """
    held = _current.get()

    @functools.wraps(function)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        token = _current.set(held)
        try:
            return function(*args, **kwargs)
        finally:
            _current.reset(token)

    return run
