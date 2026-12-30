"""The usual way: every isolated job begins with an empty folder and initialises it."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path


class InitialiseEachTime:
    def __init__(self, build: Callable[[Path], object]) -> None:
        self._build = build

    @contextmanager
    def copy(self) -> Iterator[Path]:
        with tempfile.TemporaryDirectory() as folder:
            self._build(Path(folder))
            yield Path(folder)
