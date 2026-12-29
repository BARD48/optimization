"""The usual way: a comfortable function for one item, called in a loop."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from ctypes import byref
from typing import Any

from velopt.native.reused_outputs.optimized import CallFailed


def read_each(
    function: Callable[..., Any],
    items: Iterable[Any],
    outputs: Sequence[type[Any]],
    *,
    fixed: Sequence[Any] = (),
    succeeded: Callable[[Any], object] | None = bool,
    special: Callable[[Any], object] | None = None,
    plain: Callable[[Any], tuple[Any, ...]] | None = None,
) -> list[tuple[Any, ...]]:
    """New holders and new references for every item, so nothing can be left over."""

    def one(position: int, item: Any) -> tuple[Any, ...]:
        holders = [kind() for kind in outputs]
        returned = function(*fixed, item, *[byref(holder) for holder in holders])
        if succeeded is None:
            return (returned, *[holder.value for holder in holders])
        if not succeeded(returned):
            raise CallFailed(position, item, returned)
        return tuple(holder.value for holder in holders)

    return [
        plain(item)
        if special is not None and plain is not None and special(item)
        else one(position, item)
        for position, item in enumerate(items)
    ]
