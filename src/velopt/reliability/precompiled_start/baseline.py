"""The usual way: compile at build time and let Python compare the times of the files."""

from __future__ import annotations

import compileall
import os


def compile_tree(folder: str | os.PathLike[str]) -> bool:
    """Good until something changes the time of a source: a checkout, a copy, a build tool."""
    return bool(compileall.compile_dir(os.fspath(folder), quiet=2))
