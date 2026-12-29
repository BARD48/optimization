"""The usual way: bind through the loaded library, which gives the lock up around every call."""

from __future__ import annotations

import ctypes
from collections.abc import Callable, Mapping, Sequence
from typing import Any


def bind(
    library: ctypes.CDLL, signatures: Mapping[str, tuple[Sequence[Any], Any]]
) -> dict[str, Callable[..., Any]]:
    """The right choice for everything that runs long, blocks or calls back."""
    bound: dict[str, Callable[..., Any]] = {}
    for name, (argtypes, restype) in signatures.items():
        function = library[name]
        function.argtypes, function.restype = list(argtypes), restype
        bound[name] = function
    return bound
