"""Read many items through a function with output pointers, with one set of holders.

Some libraries give details only item by item: the function takes an item and writes several
values through pointers. A comfortable wrapper creates new holders (``c_double()``) and new
references to them (``byref``) for every item. In a long sequence that can cost more than the
work of the library. Here they are made once for a whole sequence, overwritten in each step and
read out at once.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from ctypes import _SimpleCData, byref
from operator import attrgetter
from typing import Any

_value = attrgetter("value")


class CallFailed(RuntimeError):
    """The function reported a failure for one item.

    ``position`` is the place of the item in the input (from 0), ``item`` the item and
    ``returned`` what the function returned. The rows read before are dropped with the call.
    """

    def __init__(self, position: int, item: Any, returned: Any) -> None:
        super().__init__(position, item, returned)
        self.position, self.item, self.returned = position, item, returned

    def __str__(self) -> str:
        return f"item {self.position} ({self.item!r}): the call returned {self.returned!r}"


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
    """Call ``function(*fixed, item, *pointers)`` for each item and return the written values.

    ``function`` is a bound foreign function, looked up once by the caller. ``outputs`` are the
    simple ``ctypes`` types it writes through pointers, such as ``c_double`` or ``c_int``, in the
    order of the last arguments. Each row of the answer holds their values as Python objects.

    ``succeeded`` judges the return value of every call; a false answer raises
    :class:`CallFailed`, so the values of a failed call are never read. The default ``bool``
    fits functions that return zero on failure. ``succeeded=None`` says that the function has no
    status and its return value is a result: it becomes the first value of each row.

    Before each call the holders are set back to their value when new (zero or ``None``), so an
    output that the function does not write reads as it would with new holders. An item for which
    ``special(item)`` is true is not passed to ``function``; its row is ``plain(item)``. Give both
    or neither.

    Errors raised by ``ctypes`` or the callables go to the caller. The holders belong to this one
    call and are never returned, so threads may call at the same time, as far as ``function``
    itself allows it. Raises ``TypeError`` for an output type without a single value.
    """
    if (special is None) != (plain is None):
        raise ValueError("special and plain belong together")
    holders: list[Any] = [kind() for kind in outputs]
    if not holders or not all(isinstance(holder, _SimpleCData) for holder in holders):
        raise TypeError("outputs must be simple ctypes types, such as c_int or c_double")
    references = [byref(holder) for holder in holders]
    resets = [(holder, holder.value) for holder in holders]
    before = tuple(fixed)
    rows: list[tuple[Any, ...]] = []
    add = rows.append
    for position, item in enumerate(items):
        if special is not None and plain is not None and special(item):
            add(plain(item))
            continue
        for holder, empty in resets:
            holder.value = empty
        returned = function(*before, item, *references)
        if succeeded is None:
            add((returned, *map(_value, holders)))
        elif succeeded(returned):
            add(tuple(map(_value, holders)))
        else:
            raise CallFailed(position, item, returned)
    return rows
