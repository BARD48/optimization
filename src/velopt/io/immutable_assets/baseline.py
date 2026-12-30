"""The usual way: names stay as they are, so the browser has to ask about every file again."""

from __future__ import annotations

import shutil
from pathlib import Path


def publish_tree(source: str | Path, target: str | Path) -> dict[str, str]:
    """Copy the files. Returns each name mapped to its published name, which is the same."""
    source = Path(source)
    shutil.copytree(source, target, dirs_exist_ok=True)
    names = sorted(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file())
    return dict(zip(names, names, strict=True))


def cache_headers(path: str) -> dict[str, str]:
    """Any file may change under its name. The browser may keep it, and asks before each use."""
    return {"Cache-Control": "no-cache"}
