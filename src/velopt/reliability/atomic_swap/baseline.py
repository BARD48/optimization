"""The usual way: delete the old version and write the new one in its place."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path


def build_in_place(target: Path, build: Callable[[Path], object]) -> None:
    """While ``build`` runs, and for good if it fails, readers find a part."""
    if target.is_dir():
        shutil.rmtree(target)
    build(target)
