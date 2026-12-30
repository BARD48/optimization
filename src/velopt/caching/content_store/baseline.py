"""Two usual ways: start over each time, or write plain files named after the content."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable, Mapping
from pathlib import Path


class Recompute:
    """A job without a memory: each run does all the work."""

    def get_or_compute(
        self, content: bytes, settings: Mapping[str, object], compute: Callable[[], bytes]
    ) -> bytes:
        return compute()


class PlainFiles:
    """One file per input. The settings are forgotten, and a torn file is returned as it is."""

    def __init__(self, folder: str | os.PathLike[str]) -> None:
        self._folder = Path(folder)
        self._folder.mkdir(parents=True, exist_ok=True)

    def get_or_compute(
        self, content: bytes, settings: Mapping[str, object], compute: Callable[[], bytes]
    ) -> bytes:
        path = self._folder / hashlib.sha256(content).hexdigest()
        if path.exists():
            return path.read_bytes()
        data = compute()
        path.write_bytes(data)
        return data
