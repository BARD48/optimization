"""Proves that a backup of an SQLite database and its files can be restored, by restoring it.

A backup program that ends without an error has written something. Whether everything is there, and
whether the restore works at all, is known only after a restore. :func:`write_backup` therefore
notes what the original held at that moment, and :func:`rehearse_restore` runs the restore in a
temporary folder and compares.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DATABASE = "data.sqlite"
FILES = "files"
MANIFEST = "manifest.json"


@dataclass(frozen=True)
class Rehearsal:
    """What was found. ``ok`` only if everything in the manifest came back unchanged."""

    problems: tuple[str, ...]
    rows: int = 0
    files: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems


def write_backup(
    database: str | os.PathLike[str],
    files: str | os.PathLike[str],
    backup: str | os.PathLike[str],
    *,
    names: str,
) -> Path:
    """Write the database, the files it names and a manifest into the new folder ``backup``.

    ``names`` is a query that returns the names of all files the rows refer to, relative to
    ``files``. Files must not change once a row names them; new ones may be added at any time. The
    copy, the numbers in the manifest and the list of files come from one snapshot, while others may
    go on reading and, in WAL mode, writing.

    The manifest is written last: a folder without it is an unfinished backup. Raises
    ``FileExistsError`` if ``backup`` exists, ``FileNotFoundError`` if a named file is missing and
    ``ValueError`` if a name leads out of ``files``.
    """
    source, target = Path(files), Path(backup)
    with closing(sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True)) as db:
        target.mkdir(parents=True)
        db.execute("BEGIN")
        contents = _contents(db)
        named = sorted({str(name) for (name,) in db.execute(names) if name is not None})
        with closing(sqlite3.connect(target / DATABASE)) as copy:
            db.backup(copy)
        db.execute("COMMIT")
    listed = {}
    for name in named:
        place = _inside(target / FILES, name)
        place.parent.mkdir(parents=True, exist_ok=True)
        listed[name] = _file(_inside(source, name))
        shutil.copyfile(_inside(source, name), place)
    unfinished = target / f"{MANIFEST}.part"
    unfinished.write_text(json.dumps({"database": contents, "files": listed}), encoding="utf-8")
    return unfinished.replace(target / MANIFEST)


def restore_backup(backup: Path, place: Path) -> None:
    """Copy the database and the files into ``place``, without opening anything in ``backup``."""
    shutil.copyfile(backup / DATABASE, place / DATABASE)
    if (backup / FILES).is_dir():
        shutil.copytree(backup / FILES, place / FILES)


def rehearse_restore(
    backup: str | os.PathLike[str],
    restore: Callable[[Path, Path], None] = restore_backup,
    *,
    scratch: str | os.PathLike[str] | None = None,
) -> Rehearsal:
    """Restore into a temporary folder, compare with the manifest, and remove the folder again.

    ``restore(backup, place)`` has to leave the database as ``place/data.sqlite`` and the files in
    ``place/files``, and must close everything it opened. Pass the procedure that you would use in
    an emergency; its errors are reported as a problem. ``scratch`` is the folder in which the
    temporary one is made; it needs room for the whole backup. ``OSError`` is raised only if that
    folder cannot be made or removed.
    """
    source = Path(backup).resolve()
    try:
        manifest = json.loads((source / MANIFEST).read_text(encoding="utf-8"))
        expected, listed = manifest["database"], dict(manifest["files"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        return Rehearsal((f"no usable manifest: {error!r}",))
    before = _listing(source)
    with tempfile.TemporaryDirectory(prefix="rehearsal-", dir=scratch) as folder:
        place = Path(folder)
        try:
            restore(source, place)
        except Exception as error:
            problems, rows = [f"the restore failed: {error!r}"], 0
        else:
            problems, rows = _compare_database(place / DATABASE, expected)
            for name, facts in listed.items():
                problems += _compare_file(place / FILES, name, facts)
    if _listing(source) != before:
        problems.append("the restore changed the backup itself")
    return Rehearsal(tuple(problems), rows, len(listed))


def _compare_database(path: Path, expected: dict[str, Any]) -> tuple[list[str], int]:
    if not path.is_file():
        return ["the database is missing"], 0
    try:
        with closing(sqlite3.connect(path)) as db:
            ((verdict, *_), *_) = db.execute("PRAGMA integrity_check(1)")
            if verdict != "ok":
                return [f"the database is damaged: {verdict}"], 0
            found = _contents(db)
    except sqlite3.Error as error:
        return [f"the database cannot be read: {error}"], 0
    problems = []
    if found["schema"] != expected["schema"]:
        problems.append("tables, indexes, views or triggers are not the same")
    for table, (count, digest) in expected["tables"].items():
        new_count, new_digest = found["tables"].get(table, (None, None))
        if new_count is None:
            problems.append(f"table {table!r} is missing")
        elif new_count != count:
            problems.append(f"table {table!r} has {new_count} rows instead of {count}")
        elif new_digest != digest:
            problems.append(f"table {table!r} has other values in its {count} rows")
    return problems, sum(count for count, _ in found["tables"].values())


def _compare_file(root: Path, name: str, facts: list[Any]) -> list[str]:
    try:
        size, digest = _file(_inside(root, name))
    except (OSError, ValueError) as error:
        return [f"file {name!r} cannot be read: {error!r}"]
    if size != facts[0]:
        return [f"file {name!r} has {size} bytes instead of {facts[0]}"]
    return [] if digest == facts[1] else [f"file {name!r} has other contents"]


def _contents(db: sqlite3.Connection) -> dict[str, Any]:
    """Number and digest of the rows of every table, and a digest of the schema."""
    # Text that is not valid UTF-8 can be in a table, and must not stop the comparison.
    db.text_factory = lambda raw: raw.decode("utf-8", "surrogateescape")
    schema = db.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite!_%' ESCAPE '!'"
    )
    tables = db.execute(
        "SELECT name FROM sqlite_master"
        " WHERE type = 'table' AND name NOT LIKE 'sqlite!_stat%' ESCAPE '!'"
    ).fetchall()
    return {"schema": _rows(schema)[1], "tables": {name: _table(db, name) for (name,) in tables}}


def _table(db: sqlite3.Connection, name: str) -> list[Any]:
    quoted = '"' + name.replace('"', '""') + '"'
    return _rows(db.execute(f"SELECT * FROM {quoted}"))


def _rows(cursor: sqlite3.Cursor) -> list[Any]:
    """A sum of digests does not depend on the order, and notices rows that are there twice."""
    count = total = 0
    for row in cursor:
        count += 1
        total += int.from_bytes(hashlib.sha256(repr(row).encode()).digest())
    return [count, f"{total % 2**256:064x}"]


def _file(path: Path) -> list[Any]:
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
        return [file.tell(), digest]


def _inside(root: Path, name: str) -> Path:
    path = (root / name).resolve()
    if not name or not path.is_relative_to(root.resolve()):
        raise ValueError(f"{name!r} leads out of the folder")
    return path


def _listing(folder: Path) -> list[tuple[str, int, int]]:
    found = ((path, path.stat()) for path in sorted(folder.rglob("*")) if path.is_file())
    return [(str(path), stat.st_size, stat.st_mtime_ns) for path, stat in found]
