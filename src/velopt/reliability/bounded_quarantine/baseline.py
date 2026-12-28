"""The usual way: a folder for failed files that somebody will surely empty one day."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path


class KeepAll:
    def __init__(self, folder: str | os.PathLike[str]) -> None:
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._kept: list[Path] = []

    def keep(self, file: str | os.PathLike[str]) -> Path:
        target = self.folder / f"{uuid.uuid4().hex}-{Path(file).name}"
        shutil.move(file, target)
        self._kept.append(target)
        return target

    def kept(self) -> list[Path]:
        """Oldest first. Known only to the process that moved them."""
        return list(self._kept)
