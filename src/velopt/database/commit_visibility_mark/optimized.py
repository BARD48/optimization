"""Remember what a reader could see, and later ask for everything else.

A number from a sequence, or a time, is given to a row when it is written. The row becomes visible
when its transaction commits, which may be much later, and in another order. A reader that
remembers "I have seen everything up to 1000" misses 998 if that one commits last.

PostgreSQL itself knows which transactions a statement could see. This *snapshot* is a short text.
Every row carries the number of the transaction that wrote it, and a row has changed if that
transaction was not visible in the remembered snapshot.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

#: The column that :func:`track_changes` adds.
COLUMN = "changed_in"

# Transaction numbers only mean something within one history of the server: after a restore from
# a backup, or when a standby took over, the same numbers can be given out again. The snapshots of
# a standby do not say which transactions are still open, so none can be taken there.
_NOW = """
SELECT CASE WHEN NOT pg_is_in_recovery() THEN
           (SELECT system_identifier FROM pg_control_system())
           || '/' || left(pg_walfile_name(pg_current_wal_lsn()), 8) END,
       pg_current_snapshot()::text"""

_TRACK = """
ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} xid8 NOT NULL DEFAULT pg_current_xact_id();
CREATE OR REPLACE FUNCTION {function}() RETURNS trigger LANGUAGE plpgsql AS
$$ BEGIN NEW.changed_in := pg_current_xact_id(); RETURN NEW; END $$;
CREATE OR REPLACE TRIGGER velopt_changed_in BEFORE INSERT OR UPDATE ON {table}
FOR EACH ROW EXECUTE FUNCTION {function}()"""


class MarkUnusable(RuntimeError):
    """This mark says nothing about this server. Compute anew and take a new one."""


def _names(table: str) -> tuple[sql.Identifier, sql.Identifier]:
    """The table, and the trigger function in the same schema."""
    *schema, _ = table.split(".")
    return sql.Identifier(*table.split(".")), sql.Identifier(*schema, "velopt_changed_in")


def track_changes(connection: psycopg.Connection[Any], table: str) -> None:
    """Add the column ``changed_in`` to ``table``, and a trigger that fills it at every write.

    Can be repeated. Existing rows count as written now; they are not rewritten. The table is
    locked for a moment. Make an index on the column yourself, without stopping writers, if the
    table is large and few rows change.
    """
    name, function = _names(table)
    with connection.transaction():
        connection.execute(
            sql.SQL(_TRACK).format(table=name, column=sql.Identifier(COLUMN), function=function)
        )


@dataclass(frozen=True)
class VisibilityMark:
    """What was visible at one moment. Both fields are plain text and can be stored anywhere.

    Keeping a mark costs the server nothing: no transaction stays open for it.
    """

    history: str
    snapshot: str

    @classmethod
    def take(cls, connection: psycopg.Connection[Any]) -> VisibilityMark:
        """Take a mark. Do it *before* the first read of what is computed, never after it.

        A row that is committed between the mark and the read is seen now and reported as changed
        later, which costs a little work. In the other order it would never be reported.

        Raises :class:`MarkUnusable` on a standby server.
        """
        row = connection.execute(_NOW).fetchone()
        if row is None or row[0] is None:
            raise MarkUnusable("a mark can only be taken on the primary server")
        return cls(*row)

    def changed(
        self, connection: psycopg.Connection[Any], table: str, columns: Sequence[str]
    ) -> list[tuple[Any, ...]]:
        """``columns`` of all rows written by transactions that were not visible in this mark.

        That includes transactions that began long before the mark and committed after it, and the
        writes of the very transaction that took it. Deleted rows are not among them, because
        they are gone. Reads only what the statement can see: what is still open now is reported
        the next time, if the next mark is taken *before* this call.

        Raises :class:`MarkUnusable` when the server was restored or replaced since the mark.
        """
        if VisibilityMark.take(connection).history != self.history:
            raise MarkUnusable("the server was restored or replaced since this mark was taken")
        # The first condition can use an index. The second one decides.
        query = sql.SQL(
            "SELECT {columns} FROM {table} WHERE {changed} >= pg_snapshot_xmin(%(mark)s)"
            " AND NOT pg_visible_in_snapshot({changed}, %(mark)s)"
        ).format(
            columns=sql.SQL(", ").join(map(sql.Identifier, columns)),
            table=_names(table)[0],
            changed=sql.Identifier(COLUMN),
        )
        return connection.execute(query, {"mark": self.snapshot}).fetchall()
