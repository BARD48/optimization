"""Keep a library from loading an optional package that this program does not need.

Many libraries import a heavy package if it is installed, inside ``try: ... except ImportError``,
whether or not it will ever be used. While its name is hidden, that import fails as if the package
were missing, and the library goes on without it.
"""

from __future__ import annotations

import sys
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager

_lock = threading.Lock()
_hidden: Counter[str] = Counter()


class AlreadyLoaded(RuntimeError):
    """The package is loaded already, so hiding it would save nothing and could break its users."""


class NotOptional(ImportError):
    """Something in the block cannot do without the hidden package."""


@contextmanager
def hidden_imports(*names: str) -> Iterator[None]:
    """Make ``import name`` fail for each top-level package in ``names`` while the block runs.

    Import the library inside the block, and nothing else. What it decided there stays: it runs
    without the package until the process ends. Afterwards the package can be imported again by
    others.

    The names are hidden **for the whole process**. Another thread that imports one of them at the
    same time gets the ``ImportError`` too, so do this at the start, before there are threads.
    Blocks may be nested and may overlap in several threads; a name comes back after the last one.

    Raises :class:`AlreadyLoaded` before anything is hidden, and :class:`NotOptional` when an
    import of a hidden package leaves the block as an error.
    """
    wanted = set(names)
    if not wanted or any(not name.isidentifier() for name in wanted):
        raise ValueError("give the names of one or more top-level packages")
    with _lock:
        loaded = sorted(name for name in wanted if sys.modules.get(name) is not None)
        if loaded:
            raise AlreadyLoaded(f"{', '.join(loaded)}: loaded before it could be hidden")
        for name in wanted:
            _hidden[name] += 1
            sys.modules[name] = None  # type: ignore[assignment]
    try:
        yield
    except ModuleNotFoundError as error:
        missing = (error.name or "").partition(".")[0]
        if missing not in wanted:
            raise
        raise NotOptional(f"{missing} is hidden, but it is needed", name=missing) from error
    finally:
        with _lock:
            for name in wanted:
                _hidden[name] -= 1
                if not _hidden[name]:
                    del _hidden[name]
                    if sys.modules.get(name, name) is None:
                        del sys.modules[name]
