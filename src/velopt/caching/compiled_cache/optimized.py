"""Keep compiled objects, found again by the content they were compiled from.

Patterns, schemas and templates often arrive as data with each request, so "compile once at import"
is not possible. The content itself is the key here, together with the options. A source that does
not compile is remembered with its error, because it is sent again as well.
"""

from __future__ import annotations

import copy
import hashlib
import marshal
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Mapping
from typing import Any, Generic, TypeVar

C = TypeVar("C")


def _digest(source: object) -> bytes:
    """A digest that tells any two sources apart, also by the types of their values."""
    try:
        # Format 2 writes types and lengths, runs in C, and is the same for equal values. (Later
        # formats also write which objects are shared, so equal sources could differ.)
        described = marshal.dumps(source, 2)  # type: ignore[arg-type]  # others raise
    except ValueError as error:
        raise TypeError(f"a source is made of plain values only: {error}") from None
    return hashlib.sha256(described).digest()


class CompiledCache(Generic[C]):
    """At most ``max_entries`` results of ``compile(source, **options)``.

    ``errors`` are the exceptions that mean "this source is invalid". They are remembered like a
    result and raised again, as a copy without the old traceback. Any other exception reaches the
    caller and is not remembered. ``compile`` must depend on nothing but its arguments, and its
    result must be safe to share. Thread-safe; two threads that need a new source at the same time
    both compile it.
    """

    def __init__(
        self,
        compile: Callable[..., C],
        *,
        max_entries: int = 256,
        errors: tuple[type[Exception], ...] = (ValueError, re.error),
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._compile = compile
        self._max_entries = max_entries
        self._errors = errors
        self._lock = threading.RLock()
        self._entries: OrderedDict[Hashable, tuple[C | None, Exception | None]] = OrderedDict()
        self._counts = {"hits": 0, "misses": 0}

    def get(self, source: Any, /, **options: Hashable) -> C:
        """The compiled ``source``: text, bytes, or lists and dictionaries of plain values.

        ``options`` are passed to ``compile`` and are part of the key.
        """
        chosen = tuple((name, type(options[name]), options[name]) for name in sorted(options))
        key = (_digest(source), chosen)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
                self._counts["hits"] += 1
        if entry is None:
            entry = self._compiled(source, options)
            with self._lock:
                self._counts["misses"] += 1
                self._entries[key] = entry
                self._entries.move_to_end(key)
                if len(self._entries) > self._max_entries:
                    self._entries.popitem(last=False)
        result, error = entry
        if error is not None:
            raise _fresh(error)
        return result  # type: ignore[return-value]

    def stats(self) -> dict[str, int]:
        """Entries now, hits and misses since the start."""
        with self._lock:
            return {"entries": len(self._entries), **self._counts}

    def _compiled(self, source: Any, options: Mapping[str, Any]) -> tuple[C | None, Any]:
        try:
            return self._compile(source, **options), None
        except self._errors as error:
            return None, _fresh(error)


def _fresh(error: Exception) -> Exception:
    """The same error without its traceback, which would keep the variables of all callers alive."""
    try:
        again = copy.copy(error)
    except Exception:  # an exception class with a constructor of its own
        again = error
    return again.with_traceback(None)
