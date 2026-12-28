"""The usual way: keep the position in memory, so that every start begins at the beginning."""

from __future__ import annotations

import os
from pathlib import Path


class ForgetfulReader:
    """Knows nothing after a restart: the receiver has to drop what it already has."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)
        self._position = 0

    def read(self) -> list[bytes]:
        with open(self._path, "rb") as file:
            file.seek(self._position)
            data = file.read()
        end = data.rfind(b"\n") + 1
        self._position += end
        return data[:end].split(b"\n")[:-1]

    def commit(self) -> None:
        """Nothing is kept."""
        return
