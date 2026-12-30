"""A stand-in for a module that imports the real one when an attribute is first asked for."""

from __future__ import annotations

import sys
from importlib import import_module
from importlib.machinery import PathFinder
from importlib.util import find_spec
from types import ModuleType
from typing import Any


class MissingModule(ModuleNotFoundError):
    """The module behind a lazy import is not installed."""


def _is_installed(name: str) -> bool:
    """Look for a module and its parents on disk, without running any of them."""
    if name in sys.modules:
        return sys.modules[name] is not None
    top, *below = name.split(".")
    spec = find_spec(top)
    full = top
    for part in below:
        if spec is None:
            return False
        full = f"{full}.{part}"
        # find_spec(full) would import the parent package; asking with its path does not.
        spec = PathFinder.find_spec(full, spec.submodule_search_locations or [])
    return spec is not None


class LazyModule:
    """Behaves like the module ``name`` for reading attributes. Make it with :func:`lazy_import`.

    The import happens once, whichever thread comes first: Python's import lock sees to that.
    A failed import is tried again at the next use. Attributes are looked up in the module each
    time, so a test that patches the module is seen here too.
    """

    __slots__ = ("_hint", "_module", "_name")

    def __init__(self, name: str, hint: str = "") -> None:
        if not name or name.startswith("."):
            raise ValueError("a lazy import needs the absolute name of a module")
        self._name = name
        self._hint = hint
        self._module: ModuleType | None = None

    def _missing(self) -> MissingModule:
        text = f"{self._name} is needed here but not installed"
        return MissingModule(f"{text}; {self._hint}" if self._hint else text, name=self._name)

    def require(self) -> None:
        """Raise :class:`MissingModule` now if the module is not installed. Imports nothing.

        For the start of a program: a missing library is reported early, and still not loaded.
        """
        if self._module is None and not _is_installed(self._name):
            raise self._missing()

    def __getattr__(self, attribute: str) -> Any:
        if attribute in LazyModule.__slots__:  # a copy that is still being put together
            raise AttributeError(attribute)
        module = self._module
        if module is None:
            try:
                module = import_module(self._name)
            except ModuleNotFoundError as error:
                if error.name and f"{self._name}.".startswith(f"{error.name}."):
                    raise self._missing() from error
                raise  # the module is there, but something that it imports is not
            self._module = module
        return getattr(module, attribute)

    def __repr__(self) -> str:
        state = "not loaded yet" if self._module is None else "loaded"
        return f"<lazy module {self._name!r}, {state}>"


def lazy_import(name: str, *, hint: str = "") -> Any:
    """Return a stand-in for the module ``name``. ``hint`` says how to install it.

    Typed as ``Any``, as the module's attributes are not known to a type checker. Import the real
    name under ``if TYPE_CHECKING:`` to have them checked.
    """
    return LazyModule(name, hint)
