"""A database is lost and restored from a backup made before a part of it was deleted."""

from __future__ import annotations

import random
import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.restore_keeps_deletions import baseline, optimized

SCHEMA = """
CREATE TABLE document (id INTEGER PRIMARY KEY, title TEXT, file TEXT);
CREATE TABLE page (id INTEGER PRIMARY KEY, document_id INTEGER, text TEXT);
CREATE INDEX page_document ON page (document_id);
"""
TABLES = (
    optimized.RestoreTable("document", file="file"),
    optimized.RestoreTable("page", parents={"document_id": "document"}),
)
PAGES = 50


@dataclass(frozen=True)
class Loss:
    folder: tempfile.TemporaryDirectory[str]
    deleted: frozenset[int]


@dataclass(frozen=True)
class Outcome:
    kept_rows: frozenset[tuple[str, int]]
    deleted_rows: int
    deleted_files: int


def _loss(documents: int) -> Loss:
    """Every tenth document was deleted after the backup."""
    folder = tempfile.TemporaryDirectory(prefix="velopt-")
    root, pick = Path(folder.name), random.Random(documents)
    deleted = frozenset(pick.sample(range(documents), documents // 10))
    (root / "backup files").mkdir()
    with closing(sqlite3.connect(root / "backup.sqlite")) as db, db:
        db.executescript(SCHEMA)
        for number in range(documents):
            (root / "backup files" / f"{number}.txt").write_text(f"document {number}")
            row = (number, f"title {number}", f"{number}.txt")
            db.execute("INSERT INTO document VALUES (?, ?, ?)", row)
        db.executemany(
            "INSERT INTO page VALUES (?, ?, ?)",
            ((n, n % documents, f"text {n} " * 10) for n in range(documents * PAGES)),
        )
    with closing(sqlite3.connect(root / "deletions.sqlite")) as db, db:
        optimized.create_deletions(db)
        for number in deleted:
            optimized.note_deletion(db, "document", number, datetime(2030, 5, 6, tzinfo=UTC))
    return Loss(folder, deleted)


def _restored(restore: Callable[[Path, Path], object]) -> Callable[[Loss], Outcome]:
    def run(loss: Loss) -> Outcome:
        with tempfile.TemporaryDirectory(dir=loss.folder.name) as folder:
            place = Path(folder)
            (place / "files").mkdir()
            with closing(sqlite3.connect(place / "new.sqlite")) as db:
                db.executescript(SCHEMA)
            restore(Path(loss.folder.name), place)
            with closing(sqlite3.connect(place / "new.sqlite")) as db:
                rows = [("document", n, n) for (n,) in db.execute("SELECT id FROM document")]
                rows += [("page", n, d) for n, d in db.execute("SELECT id, document_id FROM page")]
            files = sum(int(path.stem) in loss.deleted for path in (place / "files").iterdir())
        kept = frozenset((kind, n) for kind, n, document in rows if document not in loss.deleted)
        return Outcome(kept, len(rows) - len(kept), files)

    return run


def _all(root: Path, place: Path) -> None:
    baseline.restore_all(
        place / "new.sqlite", root / "backup.sqlite", TABLES, place / "files", root / "backup files"
    )


def _without(root: Path, place: Path) -> None:
    optimized.restore_without(
        place / "new.sqlite",
        root / "backup.sqlite",
        root / "deletions.sqlite",
        TABLES,
        files=place / "files",
        backup_files=root / "backup files",
    )


SUITE = Suite(
    technique="reliability.restore_keeps_deletions",
    variants=(
        Variant("restore all", _restored(_all)),
        Variant("without deletions", _restored(_without)),
    ),
    datasets={
        "small": lambda: _loss(20),
        "medium": lambda: _loss(100),
        "large": lambda: _loss(400),
    },
    equivalent=lambda expected, result: expected.kept_rows == result.kept_rows,
    observe=lambda outcome: {
        "rows_restored": len(outcome.kept_rows),
        "deleted_rows_back": outcome.deleted_rows,
        "deleted_files_back": outcome.deleted_files,
    },
    time_is_secondary=True,
    notes="rows that were never deleted are compared; the time includes reading them back",
)
