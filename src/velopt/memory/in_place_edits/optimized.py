"""A chain of edits on one table, copied once at most.

Steps that each return a changed copy are safe and wasteful: every copy but the last is garbage.
What makes copying unnecessary is not the kind of step but ownership. If nobody else can see the
table, a step may change it. So the table is copied once, on the way in, and not even that when the
caller hands it over.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

Table = list[list[Any]]
Step = Callable[[Table], None]


class AlreadyHandedOver(RuntimeError):
    """An :class:`Owned` table was used a second time."""


class Owned:
    """Says: this table is yours, I will not look at it again.

    Wrap a table that nobody else refers to, best at the place where it is made:
    ``apply_edits(Owned(load()), steps)``. It can be used once.
    """

    __slots__ = ("_table",)

    def __init__(self, table: Table) -> None:
        if type(table) is not list or any(type(row) is not list for row in table):
            raise TypeError("only a list of lists can be edited in place")
        self._table: Table | None = table

    def _take(self) -> Table:
        table, self._table = self._table, None
        if table is None:
            raise AlreadyHandedOver("this table was handed over before and has been edited since")
        return table


def apply_edits(table: Sequence[Sequence[Any]] | Owned, steps: Iterable[Step]) -> Table:
    """Run ``steps`` one after the other on one table and return it.

    A step gets the table, changes it in place and returns ``None``. It may change cells, add and
    remove rows (``table[:] = ...``) and columns. A step that returns something was written for
    the copying style; its result would be lost, so that is a ``TypeError``.

    A plain ``table`` is copied once and never changed, also when a step fails. An :class:`Owned`
    one is edited itself; after an error it is half done and must be thrown away. The copy covers
    rows, not cells: cells should be values that cannot change, such as text and numbers.
    """
    own = table._take() if isinstance(table, Owned) else [list(row) for row in table]
    for number, step in enumerate(steps, 1):
        returned: Any = step(own)  # type: ignore[func-returns-value]
        if returned is not None:
            name = getattr(step, "__name__", repr(step))
            raise TypeError(
                f"step {number} ({name}) returned a {type(returned).__name__}; "
                "a step edits the table in place and returns None"
            )
    return own
