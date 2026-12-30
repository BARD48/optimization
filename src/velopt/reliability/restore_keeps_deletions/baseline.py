"""The usual way: put back everything that is in the backup and not in the database."""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

from velopt.reliability.restore_keeps_deletions.optimized import RestoreTable


def restore_all(
    target: Path, backup: Path, tables: Sequence[RestoreTable], files: Path, backup_files: Path
) -> None:
    with closing(sqlite3.connect(target)) as db:
        db.execute("ATTACH ? AS old", (str(backup),))
        with db:
            for table in tables:
                db.execute(
                    f'INSERT OR IGNORE INTO main."{table.name}" SELECT * FROM old."{table.name}"'
                )
    shutil.copytree(backup_files, files, dirs_exist_ok=True)
