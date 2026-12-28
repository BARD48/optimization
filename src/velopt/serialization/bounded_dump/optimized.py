"""The first characters of a value's JSON text, without writing the rest of it.

The value is not written and then cut; it is cut and then written. A copy is made that holds only as
much of the value as the wanted characters can show, and the fast encoder writes that copy.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable
from typing import Any


def _is_small(value: Any, room: int) -> bool:
    """Whether the value surely has few parts and little text. Looks at ``room`` parts at most."""
    waiting = [value]
    while waiting:
        part = waiting.pop()
        if isinstance(part, str):
            room -= len(part)
        elif isinstance(part, dict | list | tuple):
            room -= len(part) + 1
            if room >= 0:
                waiting.extend(part.values() if isinstance(part, dict) else part)
        if room < 0:
            return False
    return True


def _head(value: Any, room: int, sort_keys: bool) -> Any:
    """A copy of the start of ``value`` whose JSON text agrees in the first ``room`` characters.

    ``left`` counts characters that are certain: a string takes its length and two quotes, a
    container one bracket, anything else at least one. Only when enough of them stand in front of a
    part is that part left out.
    """
    left = room

    def copy(part: Any) -> Any:
        nonlocal left
        if isinstance(part, str):
            before, left = left, left - len(part) - 2
            return part if left >= 0 else part[:before]
        if isinstance(part, dict):
            left -= 1
            members = {}
            for name, member in sorted(part.items()) if sort_keys else part.items():
                if left <= 0:
                    break
                left -= len(name) + 2 if isinstance(name, str) else 2
                members[name] = copy(member)
            return members
        if isinstance(part, list | tuple):
            left -= 1
            items = []
            for item in part:
                if left <= 0:
                    break
                items.append(copy(item))
            return items
        left -= 1
        return part

    return copy(value)


def dumps_limited(
    value: Any,
    limit: int,
    *,
    ensure_ascii: bool = True,
    separators: tuple[str, str] | None = None,
    sort_keys: bool = False,
    default: Callable[[Any], Any] | None = None,
) -> tuple[str, bool]:
    """Return the first ``limit`` characters of ``value`` as JSON, and whether more would follow.

    Equals ``(text[:limit], len(text) > limit)`` for ``text = json.dumps(value, ...)`` with the
    same options. A cut text is for people and logs; it is not valid JSON.

    Raises ``ValueError`` for a negative ``limit``, and what ``json.dumps`` raises for a value it
    cannot write. A fault behind the limit is not found, because nothing looks there; a container
    that holds itself is only noticed when the value is small. What ``default`` returns is
    written as a whole, and ``default`` is not called for parts behind the limit.

    The value must not be changed by another thread meanwhile. It does not wait.
    """
    if limit < 0:
        raise ValueError(f"limit must not be negative, not {limit}")
    if not _is_small(value, limit + 1000):
        # Nested too deeply for a Python function? The encoder can go deeper.
        with contextlib.suppress(RecursionError):
            value = _head(value, limit + 1, sort_keys)
    text = json.dumps(
        value,
        ensure_ascii=ensure_ascii,
        separators=separators,
        sort_keys=sort_keys,
        default=default,
    )
    return text[:limit], len(text) > limit
