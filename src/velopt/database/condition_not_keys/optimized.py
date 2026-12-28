"""Hand the searching part the condition itself, not the list of keys it stands for.

One part of a program knows which items a caller may use, another part searches. When the first
writes the answer out as keys, every request reads and ships all of them, and a list that is cut at
a cap loses items without a word. The condition is a few names. It travels as it is, and the
database evaluates it next to the rows, through an index.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

Row = dict[str, Any]
Rules = Mapping[str, Callable[[Row], bool]]
_STYLES = ("sqlite", "postgresql")


def _quoted(name: str) -> str:
    """The name in quotes. Anything but a plain name is refused, so no SQL can hide in it."""
    if not name.isidentifier():
        raise ValueError(f"not a plain table or column name: {name!r}")
    return f'"{name}"'


def _values(values: Iterable[Any], what: str) -> frozenset[Any]:
    if isinstance(values, str | bytes):
        raise ValueError(f"{what} must be a collection of values, not one string")
    found = frozenset(values)
    if not all(type(value) in (int, str) for value in found):
        raise ValueError(f"{what} may hold only int and str, and no None")
    return found


@dataclass(frozen=True)
class AccessCondition:
    """What a caller may use: rows of the ``scopes``, without the ``excluded`` keys.

    This is the one definition. :meth:`allows` is its meaning, :meth:`clause` the same as SQL.
    No scopes means no rows, never all rows. A row whose scope is NULL is nobody's.

    ``rules`` names further conditions that the database cannot express. They are functions of a
    row, given to :meth:`select` by the searching side, and run on the rows the SQL lets through.
    A rule that is named but not given is an error, so it cannot be left out by accident.

    Immutable, so it may be shared between threads.
    """

    scopes: frozenset[Any]
    excluded: frozenset[Any] = frozenset()
    rules: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "scopes", _values(self.scopes, "scopes"))
        object.__setattr__(self, "excluded", _values(self.excluded, "excluded"))
        if isinstance(self.rules, str):
            raise ValueError("rules must be a collection of names, not one string")
        object.__setattr__(self, "rules", tuple(sorted(set(self.rules))))

    def allows(self, scope: Hashable, key: Hashable) -> bool:
        """The condition without its rules, for one row."""
        return scope in self.scopes and key not in self.excluded

    def as_dict(self) -> dict[str, Any]:
        """A plain form to send to the searching part."""
        return {
            "scopes": sorted(self.scopes, key=repr),
            "excluded": sorted(self.excluded, key=repr),
            "rules": list(self.rules),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AccessCondition:
        """Read :meth:`as_dict`. A missing or unknown field is an error, not an open condition."""
        if set(data) != {"scopes", "excluded", "rules"}:
            raise ValueError("a condition has exactly the fields scopes, excluded and rules")
        return cls(data["scopes"], data["excluded"], data["rules"])

    def clause(
        self, style: str, *, scope_column: str = "scope", key_column: str = "id"
    ) -> tuple[str, list[Any]]:
        """A SQL condition and its parameters, for ``"sqlite"`` or ``"postgresql"`` (psycopg).

        Every value is a bound parameter, and there are at most two of them however many values the
        condition holds. ``rules`` are not part of it. On PostgreSQL all scopes must have one type,
        as must all excluded keys.
        """
        if style not in _STYLES:
            raise ValueError(f"style must be one of {', '.join(_STYLES)}")
        scope, key = _quoted(scope_column), _quoted(key_column)
        if not self.scopes:
            return ("0" if style == "sqlite" else "false"), []
        parts: list[str] = []
        params: list[Any] = []
        for column, values, member, outside in (
            (scope, self.scopes, True, False),
            (key, self.excluded, False, True),
        ):
            if outside and not values:
                continue
            ordered = sorted(values, key=repr)
            if style == "sqlite":
                word = "IN" if member else "NOT IN"
                parts.append(f"{column} {word} (SELECT value FROM json_each(?))")
                params.append(json.dumps(ordered))
            else:
                parts.append(f"{column} = ANY(%s)" if member else f"{column} <> ALL(%s)")
                params.append(ordered)
        return f"({' AND '.join(parts)})", params

    def select(
        self,
        connection: Any,
        table: str,
        columns: Sequence[str],
        *,
        order_by: str,
        limit: int | None = None,
        rules: Rules | None = None,
        scope_column: str = "scope",
        key_column: str = "id",
    ) -> list[tuple[Any, ...]]:
        """``columns`` of the allowed rows of ``table``, ordered by ``order_by`` and then key.

        ``connection`` is a ``sqlite3`` or a psycopg connection; one call is one statement. Without
        rules the database applies ``limit``. With rules it cannot: rows are then taken until
        ``limit`` of them pass. ``sqlite3`` reads no further than that; psycopg's ordinary cursor
        receives all rows the SQL lets through. A rule gets a dict of the selected columns.

        Raises ``ValueError`` for a bad name, a negative limit or a rule that was not given.
        """
        if limit is not None and limit < 0:
            raise ValueError("limit must not be negative")
        missing = [name for name in self.rules if name not in (rules or {})]
        if missing:
            raise ValueError(f"the condition names rules that were not given: {missing}")
        checks = [(rules or {})[name] for name in self.rules]
        style = "sqlite" if isinstance(connection, sqlite3.Connection) else "postgresql"
        where, params = self.clause(style, scope_column=scope_column, key_column=key_column)
        shown = ", ".join(map(_quoted, columns))
        query = (
            f"SELECT {shown} FROM {_quoted(table)} WHERE {where} "
            f"ORDER BY {_quoted(order_by)}, {_quoted(key_column)}"
        )
        if limit is not None and not checks:
            query += f" LIMIT {int(limit)}"
        if limit == 0 or not self.scopes:
            return []
        cursor = connection.cursor()
        try:
            cursor.execute(query, params)
            found: list[tuple[Any, ...]] = []
            for row in cursor:
                values = tuple(row)
                if all(check(dict(zip(columns, values, strict=True))) for check in checks):
                    found.append(values)
                    if len(found) == limit:
                        break
            return found
        finally:
            cursor.close()


@dataclass(frozen=True)
class ParityReport:
    """Keys on which the condition and another way of saying who may see what differ."""

    missing: frozenset[Any]
    extra: frozenset[Any]

    @property
    def equal(self) -> bool:
        return not self.missing and not self.extra


def check_parity(
    connection: Any,
    table: str,
    condition: AccessCondition,
    expected: Iterable[Any],
    *,
    rules: Rules | None = None,
    columns: Sequence[str] = (),
    scope_column: str = "scope",
    key_column: str = "id",
) -> ParityReport:
    """Compare the keys the condition selects with ``expected``, say from the old expansion.

    ``columns`` are the further columns the rules read. ``missing`` are expected keys that the
    condition does not select, ``extra`` the other way round. Run it on real data before the old
    way is removed.
    """
    wanted = [key_column, *(name for name in columns if name != key_column)]
    rows = condition.select(
        connection,
        table,
        wanted,
        order_by=key_column,
        rules=rules,
        scope_column=scope_column,
        key_column=key_column,
    )
    actual, expected = {row[0] for row in rows}, set(expected)
    return ParityReport(frozenset(expected - actual), frozenset(actual - expected))
