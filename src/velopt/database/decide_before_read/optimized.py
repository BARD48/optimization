"""Decide first, read second.

Code grows a query at the top and, further down, a condition that drops the answer: the caller has
no right to it, the option is off. If the condition depends only on what was known before the query,
it belongs in front of it. The risk in moving it is that the early test is not quite the late one,
so this module also has a helper that compares the two for every combination of their inputs.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from itertools import product
from typing import Any


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def load_if_needed(
    connection: sqlite3.Connection,
    table: str,
    columns: Sequence[str],
    *,
    needed: bool,
    order_by: str,
    where: str = "1 = 1",
    parameters: Mapping[str, Any] | None = None,
) -> list[Any]:
    """``columns`` of the rows that meet ``where``, or ``[]`` without a query if not ``needed``.

    ``needed`` is the whole decision, made by the caller before the call. It has no default, so
    that nobody forgets it. ``where`` is SQL written in the program, never text from a user; values
    go in as ``:name`` through ``parameters``.

    Names are checked in both cases, so a wrong one is found although the rows are not needed.
    Raises ``ValueError`` for a bad name or no columns.
    """
    if not columns:
        raise ValueError("at least one column")
    source = _quoted(table)
    shown = ", ".join(f"{source}.{_quoted(column)}" for column in columns)
    order = f"{source}.{_quoted(order_by)}"
    if not needed:
        return []
    return connection.execute(
        f"SELECT {shown} FROM {source} WHERE {where} ORDER BY {order}", parameters or {}
    ).fetchall()


def first_disagreement(
    early: Callable[..., bool], late: Callable[..., bool], **choices: Iterable[Any]
) -> dict[str, Any] | None:
    """The first combination of inputs for which the two tests differ, or ``None``.

    ``choices`` names each input with all values it can take:
    ``first_disagreement(early, late, owner=(True, False), role=ROLES)``. Both tests are called
    with keywords for the full product, so this is a proof for flags and enumerations, and only a
    sample for open ranges. Results are compared as true or false. An input without values raises
    ``ValueError``, because nothing would be compared.
    """
    values = {name: tuple(options) for name, options in choices.items()}
    empty = [name for name, options in values.items() if not options]
    if empty:
        raise ValueError(f"no values to try for {', '.join(empty)}")
    for combination in product(*values.values()):
        inputs = dict(zip(values, combination, strict=True))
        if bool(early(**inputs)) != bool(late(**inputs)):
            return inputs
    return None
