"""The usual way: a setting that switches from the old function to the new one."""

from __future__ import annotations

from collections.abc import Callable
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def switched(old: Callable[P, R], new: Callable[P, R], *, use_new: bool) -> Callable[P, R]:
    """From the moment of the switch every caller gets what the new function makes of it."""
    return new if use_new else old
