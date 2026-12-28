"""Remember that an optional module is not installed.

Python caches modules it has found, not those it has not. ``try: import x`` inside a function
searches every folder of ``sys.path`` again at each call. The import system has a documented way to
stop that: ``sys.modules[name] = None`` makes ``import name`` fail at once, with the same exception.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from importlib import import_module
from importlib.util import find_spec
from types import ModuleType
from typing import Any


def _first_missing(name: str) -> str | None:
    """The first part of ``a.b.c`` that does not exist, or ``None`` if nothing is missing.

    Looking for ``a.b`` imports ``a``, as ``import a.b`` would.
    """
    parts = name.split(".")
    if not all(parts):
        raise ValueError(f"not a full module name: {name!r}")
    for length in range(1, len(parts) + 1):
        prefix = ".".join(parts[:length])
        if prefix in sys.modules:
            if sys.modules[prefix] is None:
                return prefix
            continue
        try:
            if find_spec(prefix) is None:
                return prefix
        except ModuleNotFoundError as error:
            # "a" is a plain module, so "a.b" cannot exist. Any other name means that "a" itself
            # is broken: it is there, and its own error must stay visible.
            return prefix if error.name == prefix else None
        except ImportError:
            return None
    return None


def remember_absent(*names: str) -> Callable[[], None]:
    """Make ``import name`` fail at once for those of ``names`` that are not installed.

    Works for every import of the process, also in code that is not yours. A module that exists is
    left alone, even one that fails while it is imported. Returns a function that undoes it, to be
    called before a module is installed at run time. Thread-safe.
    """
    modules: dict[str, Any] = sys.modules
    recorded: list[str] = []
    for name in names:
        missing = _first_missing(name)
        if missing is None:
            continue
        # Both: "import a.b" asks for a.b first, "import a.c" gets no further than a.
        for entry in {missing, name}:
            # setdefault, so that a module that another thread imported just now is not overwritten.
            if entry not in modules and modules.setdefault(entry, None) is None:
                recorded.append(entry)

    def undo() -> None:
        while recorded:
            entry = recorded.pop()
            if entry in modules and modules[entry] is None:
                del modules[entry]

    return undo


def optional_import(name: str) -> ModuleType:
    """Import ``name``. If it is not installed, remember that and raise what ``import`` raises.

    The exception is a :class:`ModuleNotFoundError` (an ``ImportError``) at the first call and at
    each later one. An installed module that is broken raises its own error, which is not
    remembered.
    """
    try:
        return import_module(name)
    except ModuleNotFoundError as error:
        if error.name is not None and (name == error.name or name.startswith(f"{error.name}.")):
            remember_absent(name)
        raise
