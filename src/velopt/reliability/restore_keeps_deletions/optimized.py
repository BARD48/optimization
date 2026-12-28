"""Brings back the rows and files of a backup, except for what was deleted after it was made.

A backup knows nothing of later deletions, so restoring all of it brings back what people wanted
gone. Every deletion therefore leaves a record, kept where the loss of the database does not reach
it. :func:`restore_without` reads those records first, and refuses to start without them.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from collections.abc import Collection, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import product
from pathlib import Path


class DeletionsUnknown(RuntimeError):
    """The deletion records are missing, unreadable or too old. Nothing was restored."""


@dataclass(frozen=True)
class RestoreTable:
    """A table to restore. ``parents`` maps a column to the table whose key it holds.

    A row whose parent was deleted is gone too. ``file`` is a column with the name of a file.
    """

    name: str
    key: str = "id"
    parents: Mapping[str, str] = field(default_factory=dict)
    file: str | None = None


@dataclass(frozen=True)
class Restored:
    """Rows brought back and rows of the backup that were left out, by table, and files copied."""

    rows: dict[str, int]
    left_out: dict[str, int]
    files: int


def create_deletions(db: sqlite3.Connection) -> None:
    """Make the table of deletion records, if there is none. An empty one says: none deleted."""
    db.execute(
        "CREATE TABLE IF NOT EXISTS deletion"
        " (kind TEXT NOT NULL, key NOT NULL, deleted_at TEXT NOT NULL, PRIMARY KEY (kind, key))"
    )


def note_deletion(db: sqlite3.Connection, table: str, key: int | str, when: datetime) -> None:
    """Record that a row is deleted. Dependent rows need no record of their own."""
    if when.utcoffset() is None:
        raise ValueError("the time needs a zone")
    stamp = when.astimezone(UTC).isoformat(timespec="microseconds")
    db.execute("INSERT OR REPLACE INTO deletion VALUES (?, ?, ?)", (table, key, stamp))


def restore_without(
    target: str | os.PathLike[str],
    backup: str | os.PathLike[str],
    deletions: str | os.PathLike[str],
    tables: Sequence[RestoreTable],
    *,
    files: str | os.PathLike[str] | None = None,
    backup_files: str | os.PathLike[str] | None = None,
    leave_out: Collection[str] = (),
) -> Restored:
    """Add to ``target`` all rows of ``backup`` that it does not have, but none that was deleted.

    ``target`` is an existing database with all tables, empty or in use; rows that it has are not
    changed. ``deletions`` is the database with the current records; it may be ``target`` itself.
    Deleted rows and their dependents are also removed from ``target``, and the records are written
    into it. Files are copied from ``backup_files`` to ``files`` before the rows can be seen; files
    that belonged only to deleted rows are removed after that.

    It is one transaction: after an error nothing has changed, except that copied files may be left.
    Running it again changes nothing, or finishes what was interrupted. Raises
    :class:`DeletionsUnknown` as above, ``ValueError`` for tables of the backup that are neither in
    ``tables`` nor in ``leave_out``, ``FileNotFoundError`` for a missing file and ``sqlite3.Error``.
    """
    unknown = {parent for table in tables for parent in table.parents.values()}
    unknown -= {table.name for table in tables}
    if unknown:
        raise ValueError(f"parents that are not restored: {', '.join(sorted(unknown))}")
    if any(table.file for table in tables) and (files is None or backup_files is None):
        raise ValueError("a table names files: files and backup_files are needed")
    if not Path(deletions).is_file():
        raise DeletionsUnknown(f"there is no database with deletion records at {deletions}")
    with closing(sqlite3.connect(_uri(target, "mode=rw"), uri=True, isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        # A finished backup is one file. "immutable" keeps SQLite from making others next to it.
        alone = not Path(f"{os.fspath(backup)}-wal").exists()
        db.execute("ATTACH ? AS old", (_uri(backup, "immutable=1" if alone else "mode=ro"),))
        # The target attached a second time would block its own commit.
        records = "main" if os.path.samefile(target, deletions) else "records"
        if records != "main":
            try:
                db.execute("ATTACH ? AS records", (_uri(deletions, "mode=ro"),))
            except sqlite3.DatabaseError as error:
                raise DeletionsUnknown(f"the deletion records cannot be read: {error}") from error
        db.execute("BEGIN IMMEDIATE")
        try:
            run = _Run(db, tables, leave_out)
            run.read_records(records)
            run.find_gone()
            rows, left_out = run.move_rows()
            copied = sum(
                _copy(_inside(backup_files, name), _inside(files, name))
                for name in run.files_to_copy()
            )
            loose = run.files_to_remove()
            if records != "main":
                create_deletions(db)
                db.execute("INSERT OR IGNORE INTO main.deletion SELECT * FROM temp.record")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")
    for name in loose:
        _inside(files, name).unlink(missing_ok=True)
    return Restored(rows, left_out, copied)


class _Run:
    """The steps inside the transaction. Schema ``main`` is the target, ``old`` the backup."""

    def __init__(
        self, db: sqlite3.Connection, tables: Sequence[RestoreTable], leave_out: Collection[str]
    ) -> None:
        self._db, self._tables = db, tables
        found = db.execute(
            "SELECT name FROM old.sqlite_master"
            " WHERE type = 'table' AND name NOT LIKE 'sqlite!_%' ESCAPE '!'"
        )
        self._old = {name for (name,) in found}
        forgotten = self._old - {table.name for table in tables} - {"deletion", *leave_out}
        if forgotten:
            raise ValueError(f"no decision about these tables: {', '.join(sorted(forgotten))}")

    def _sql(
        self, statement: str, table: RestoreTable, *values: str, **names: str
    ) -> sqlite3.Cursor:
        quoted = {
            "name": table.name,
            "key": table.key,
            "file": table.file or "",
            "gone": f"gone from {table.name}",
            "index": f"keys gone from {table.name}",
            **names,
        }
        # Unlike a name in double quotes, one in backticks is never taken for a string.
        quoted = {name: f"`{text.replace('`', '``')}`" for name, text in quoted.items()}
        return self._db.execute(statement.format(**quoted), values)

    def _sides(self, table: RestoreTable) -> tuple[str, ...]:
        """A backup may be older than a table."""
        return ("main", "old") if table.name in self._old else ("main",)

    def read_records(self, schema: str) -> None:
        try:
            self._db.execute(
                f"CREATE TEMP TABLE record AS SELECT kind, key, deleted_at FROM {schema}.deletion"
            )
        except sqlite3.DatabaseError as error:
            raise DeletionsUnknown(f"the deletion records cannot be read: {error}") from error
        if "deletion" in self._old:
            newest = "SELECT coalesce(max(deleted_at), '') FROM"
            now, then = self._db.execute(
                f"SELECT ({newest} temp.record), ({newest} old.deletion)"
            ).fetchone()
            if then > now:
                raise DeletionsUnknown(
                    f"the records end at {now or 'none'}, the backup's at {then}"
                )

    def find_gone(self) -> None:
        """Fill one temporary table for each table with the keys of the rows that must not be."""
        # The plus lets a key that was recorded as a number match one that is stored as text.
        for table in self._tables:
            self._sql(
                "CREATE TEMP TABLE {gone} AS SELECT {key} AS key FROM main.{name} WHERE 0", table
            )
            self._sql("CREATE UNIQUE INDEX temp.{index} ON {gone} (key)", table)
            for side in self._sides(table):
                self._sql(
                    "INSERT OR IGNORE INTO temp.{gone} SELECT row.{key} FROM temp.record"
                    " JOIN {side}.{name} AS row ON row.{key} = +record.key WHERE record.kind = ?",
                    table,
                    table.name,
                    side=side,
                )
        before = -1
        while before != self._db.total_changes:  # a child can be the parent of others
            before = self._db.total_changes
            for table in self._tables:
                for (column, parent), side in product(table.parents.items(), self._sides(table)):
                    self._sql(
                        "INSERT OR IGNORE INTO temp.{gone} SELECT row.{key} FROM temp.{above}"
                        " AS parent JOIN {side}.{name} AS row ON row.{column} = parent.key",
                        table,
                        side=side,
                        column=column,
                        above=f"gone from {parent}",
                    )

    def move_rows(self) -> tuple[dict[str, int], dict[str, int]]:
        """Remove what is gone and add what is missing. Returns rows added and left out."""
        self._db.execute("PRAGMA defer_foreign_keys = ON")
        self._db.execute("CREATE TEMP TABLE loose (name TEXT PRIMARY KEY)")
        added, left_out = {}, {}
        is_gone = "{key} IN (SELECT key FROM temp.{gone})"
        for table in self._tables:
            for side in self._sides(table) if table.file else ():
                self._sql(
                    "INSERT OR IGNORE INTO temp.loose SELECT {file} FROM {side}.{name}"
                    " WHERE {file} IS NOT NULL AND " + is_gone,
                    table,
                    side=side,
                )
            self._sql("DELETE FROM main.{name} WHERE " + is_gone, table)
            added[table.name] = left_out[table.name] = 0
            if table.name not in self._old:
                continue
            found = self._db.execute("SELECT name FROM pragma_table_info(?, 'old')", (table.name,))
            columns = {f"column {number}": name for number, (name,) in enumerate(found)}
            listed = ", ".join(f"{{{column}}}" for column in columns)
            added[table.name] = self._sql(
                f"INSERT INTO main.{{name}} ({listed}) SELECT {listed} FROM old.{{name}} AS row"
                " WHERE NOT EXISTS (SELECT 1 FROM main.{name} AS here WHERE here.{key} = row.{key})"
                " AND NOT " + is_gone,
                table,
                **columns,
            ).rowcount
            ((left_out[table.name],),) = self._sql(
                "SELECT count(*) FROM old.{name} WHERE " + is_gone, table
            )
        return added, left_out

    def files_to_copy(self) -> list[str]:
        """Files of rows that are as they were in the backup, also from an earlier run."""
        names: set[str] = set()
        for table in self._tables:
            if table.file and table.name in self._old:
                found = self._sql(
                    "SELECT here.{file} FROM main.{name} AS here JOIN old.{name} AS row"
                    " ON row.{key} = here.{key} AND row.{file} = here.{file}",
                    table,
                )
                names.update(name for (name,) in found)
        return sorted(names)

    def files_to_remove(self) -> list[str]:
        """Files of rows that are gone, unless another row names them too."""
        for table in self._tables:
            if table.file:
                self._sql(
                    "DELETE FROM temp.loose WHERE name IN (SELECT {file} FROM main.{name})", table
                )
        return [name for (name,) in self._db.execute("SELECT name FROM temp.loose")]


def _copy(source: Path, place: Path) -> bool:
    if place.exists():
        return False
    place.parent.mkdir(parents=True, exist_ok=True)
    part = place.with_name(f"{place.name}.part")
    shutil.copy2(source, part)
    part.replace(place)
    return True


def _inside(root: str | os.PathLike[str] | None, name: str) -> Path:
    folder = Path(root or ".").resolve()
    path = (folder / name).resolve()
    if path == folder or not path.is_relative_to(folder):
        raise ValueError(f"file name {name!r} leads out of the folder")
    return path


def _uri(path: str | os.PathLike[str], options: str) -> str:
    return f"{Path(path).resolve().as_uri()}?{options}"
