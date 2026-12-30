"""The usual way: every part of a request computes what it needs."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])


@contextmanager
def request_scope() -> Iterator[None]:
    """The interface of the optimized version, without a memory."""
    yield


def memo(function: F) -> F:
    """The function as it is."""
    return function
