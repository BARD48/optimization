"""An album was deleted after the backup. The database is lost, the backup is restored."""

from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from velopt.reliability.restore_keeps_deletions import (
    RestoreTable,
    create_deletions,
    note_deletion,
    restore_without,
)

SCHEMA = """
CREATE TABLE album (id INTEGER PRIMARY KEY, title TEXT);
CREATE TABLE photo (id INTEGER PRIMARY KEY, album_id INTEGER REFERENCES album, file TEXT);
"""
TABLES = (
    RestoreTable("album"),
    RestoreTable("photo", parents={"album_id": "album"}, file="file"),
)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for place in ("backup files", "files"):
            (root / place).mkdir()
        with closing(sqlite3.connect(root / "backup.sqlite")) as db, db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO album VALUES (?, ?)", [(1, "summer"), (2, "private")])
            for photo in range(1, 7):
                (root / "backup files" / f"{photo}.jpg").write_text(f"photo {photo}")
                row = (photo, 1 + photo % 2, f"{photo}.jpg")
                db.execute("INSERT INTO photo VALUES (?, ?, ?)", row)

        # After the backup. The records are not kept in the database that they are about.
        with closing(sqlite3.connect(root / "deletions.sqlite")) as records, records:
            create_deletions(records)
            note_deletion(records, "album", 2, datetime(2030, 5, 6, tzinfo=UTC))

        with closing(sqlite3.connect(root / "new.sqlite")) as db:
            db.executescript(SCHEMA)
        for attempt in ("first", "second"):
            result = restore_without(
                root / "new.sqlite",
                root / "backup.sqlite",
                root / "deletions.sqlite",
                TABLES,
                files=root / "files",
                backup_files=root / "backup files",
            )
            print(f"{attempt} run: added {result.rows}, left out {result.left_out}")
        print("files:", sorted(path.name for path in (root / "files").iterdir()))


if __name__ == "__main__":
    main()
