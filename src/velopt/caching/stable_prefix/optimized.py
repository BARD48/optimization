"""Requests that begin the same way for as long as possible.

Some services keep the work they did for the beginning of a request and reuse it when the next one
starts with the same bytes. A time stamp in the first line, or a mapping whose members arrive in
another order, ends that at once. Here every part says how often it changes, the parts that change
least go first, and equal content always gives equal bytes.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

#: How often a part changes, the rarest first.
RATES = ("constant", "session", "request")


@dataclass(frozen=True, slots=True)
class Part:
    """One piece of a request.

    ``content`` is text or anything JSON can hold; sets are allowed too. ``changes`` is
    ``"constant"``, ``"session"`` or ``"request"``. The order of ``pinned`` parts carries meaning:
    they are never moved past each other.
    """

    name: str
    content: Any
    changes: str = "request"
    pinned: bool = False

    def __post_init__(self) -> None:
        if self.changes not in RATES:
            raise ValueError(f"changes must be one of {', '.join(RATES)}, not {self.changes!r}")


def order_parts(parts: Iterable[Part]) -> list[Part]:
    """The same parts, those that change least first; equal rates keep the order they came in.

    A pinned part goes no further to the front than the pinned parts before it, so a constant one
    that follows a volatile one stays behind it.
    """
    ranked = []
    floor = 0
    for part in parts:
        rank = RATES.index(part.changes)
        if part.pinned:
            rank = floor = max(floor, rank)
        ranked.append((rank, part))
    return [part for _, part in sorted(ranked, key=lambda item: item[0])]


def _json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
        default=_sorted_set,
    )


def _sorted_set(value: Any) -> list[Any]:
    if isinstance(value, set | frozenset):
        return sorted(value, key=_json)
    raise TypeError(
        f"a part cannot hold a {type(value).__name__}; turn it into text or numbers first"
    )


def encode_parts(parts: Iterable[Part]) -> bytes:
    """One JSON line ``[name, content]`` for each part, in the order given.

    Equal content gives equal bytes in every process: members are sorted by key, sets by value.
    Raises :class:`TypeError` for what JSON cannot hold, a date for example, and
    :class:`ValueError` for NaN and infinity.
    """
    return "".join([f"{_json([part.name, part.content])}\n" for part in parts]).encode()


def common_prefix(first: bytes | str, second: bytes | str) -> int:
    """How many bytes, or characters of two texts, are equal from the start.

    Blocks are compared as a whole, and only the one that differs is halved until the place is
    found. Raises :class:`TypeError` when one argument is text and the other is not.
    """
    if isinstance(first, str) is not isinstance(second, str):
        raise TypeError("compare text with text or bytes with bytes")
    at, end = 0, min(len(first), len(second))
    step = 4096
    while step and at < end:
        stop = min(at + step, end)
        if first[at:stop] == second[at:stop]:
            at = stop
        else:
            step = (stop - at) // 2
    return at
