"""The usual way: the backup ended without an error and is not empty, so it is good."""

from __future__ import annotations

from pathlib import Path


def looks_finished(backup: Path) -> bool:
    """The last file of the backup is there, and the database has a size."""
    database = backup / "data.sqlite"
    return (
        (backup / "manifest.json").is_file() and database.is_file() and database.stat().st_size > 0
    )
