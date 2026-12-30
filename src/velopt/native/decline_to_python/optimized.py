"""A fast route that may say "not me", and a general route that then works on the same bytes.

Compiled code is quickest when it handles only the ordinary case and declines the rest. What must
not happen is that declining repeats the work around it: the body of a request can be read once, a
message can be taken from a queue once. So the input is read before either route is tried, and both
get the same object.
"""

from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Callable
from typing import Any, Generic, TypeVar

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]

T = TypeVar("T")


def native_function(name: str) -> Callable[..., Any] | None:
    """The function of the compiled extension with this name.

    ``None`` if the extension is not installed, or is an older one without this function.
    """
    return getattr(_native, name, None)


class NativeFirst(Generic[T]):
    """Answers from ``native`` where it can and from ``python`` otherwise, and counts both.

    ``native(body)`` returns the answer, or ``None`` to decline; it must have no side effects. An
    ``Exception`` from it also counts as declining, because only the Python route decides what is
    an error. ``native`` itself may be ``None``: the route does not exist here. ``python(body)``
    must be able to answer everything; what it raises is passed on unchanged.

    Exceptions that are not an ``Exception``, such as ``KeyboardInterrupt`` or
    ``asyncio.CancelledError``, are never caught, whichever route raises them.

    One object can be shared by threads. The routes run without a lock; only counting takes one.
    """

    def __init__(self, native: Callable[[bytes], T | None] | None, python: Callable[[bytes], T]):
        self._native_route = native
        self._python_route = python
        self._counts: Counter[str] = Counter()
        self._lock = threading.Lock()

    def __call__(self, read: Callable[[], bytes]) -> T:
        """Call ``read`` exactly once and answer from what it returns.

        An exception from ``read`` is passed on, and nothing is counted.
        """
        return self.answer(read())

    def answer(self, body: bytes) -> T:
        """Answer from a body that has been read already."""
        reason = "absent"
        if self._native_route is not None:
            try:
                answer = self._native_route(body)
            except Exception as error:
                reason = f"failed: {type(error).__name__}"
            else:
                if answer is not None:
                    self._count("native")
                    return answer
                reason = "declined"
        self._count(reason)
        return self._python_route(body)

    def _count(self, route: str) -> None:
        with self._lock:
            self._counts[route] += 1

    def counts(self) -> dict[str, int]:
        """How often each route was taken; the values add up to the number of bodies.

        ``native`` answered; ``declined``, ``absent`` and ``failed: <type>`` went to Python for that
        reason. An answer that Python refuses with an exception is counted as well.
        """
        with self._lock:
            return dict(self._counts)
