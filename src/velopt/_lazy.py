"""Lets a domain offer names from all its techniques without loading any of them."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from importlib import import_module
from types import ModuleType
from typing import Any


class _Domain(ModuleType):
    """A package whose public names win over its submodules.

    A technique and its main function often share a name. After importing a submodule, Python binds
    it in the package, and ``from velopt.memory import lazy_import`` would then give the module or
    the function, depending on what was imported before.
    """

    def __setattr__(self, name: str, value: Any) -> None:
        if isinstance(value, ModuleType) and name in self.__dict__.get("__all__", ()):
            return
        super().__setattr__(name, value)


def exports(
    package: str, names: Mapping[str, str]
) -> tuple[Callable[[str], Any], Callable[[], list[str]], list[str]]:
    """Build ``__getattr__``, ``__dir__`` and ``__all__`` for ``package`` (PEP 562).

    ``names`` maps a public name to the technique that defines it. The technique is imported when
    the name is first asked for, and the name is then kept, so later uses cost nothing extra.
    """

    def __getattr__(name: str) -> Any:
        technique = names.get(name)
        if technique is None:
            raise AttributeError(f"module {package!r} has no attribute {name!r}")
        value = getattr(import_module(f"{package}.{technique}"), name)
        setattr(sys.modules[package], name, value)
        return value

    def __dir__() -> list[str]:
        return sorted({*vars(sys.modules[package]), *names})

    sys.modules[package].__class__ = _Domain
    return __getattr__, __dir__, sorted(names)
