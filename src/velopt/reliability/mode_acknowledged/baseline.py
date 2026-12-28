"""The usual way: a flag that every process reads from time to time."""

from __future__ import annotations

import os
from pathlib import Path


class ModeFlag:
    """The mode is switched when the file is written. Who has read it, nobody knows."""

    def __init__(self, path: str | os.PathLike[str], *, default: str) -> None:
        self._path, self._default = Path(path), default

    def ask(self, mode: str) -> None:
        part = self._path.with_name(f"{self._path.name}.part")
        part.write_text(mode, encoding="utf-8")
        part.replace(self._path)

    def wanted(self) -> str:
        try:
            return self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return self._default
