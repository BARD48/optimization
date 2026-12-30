"""The usual way: unpack everything the archive holds."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import BinaryIO


def extract_archive(source: str | Path | BinaryIO, folder: str | Path) -> list[Path]:
    """``extractall`` cleans the names but accepts any number of files and any size."""
    with zipfile.ZipFile(source) as archive:
        archive.extractall(folder)
        return [Path(folder) / name for name in archive.namelist() if not name.endswith("/")]
