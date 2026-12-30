"""The usual way: replace a function by one that fails, and trust that it was called."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def failing(
    function: Callable[..., Any],
    call: int,
    error: Callable[[], BaseException] = ConnectionError,
) -> Callable[..., Any]:
    """``function``, except that its call number ``call`` raises ``error``. If there is one."""
    calls = 0

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == call:
            raise error()
        return function(*args, **kwargs)

    return wrapper
