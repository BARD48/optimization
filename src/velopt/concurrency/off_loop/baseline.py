"""The usual way: call the function where you are, on the event loop."""

from __future__ import annotations

from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


async def run_heavy(function: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs) -> R:
    """``async`` in name only: nothing else runs on the loop until the function returns."""
    return function(*args, **kwargs)
