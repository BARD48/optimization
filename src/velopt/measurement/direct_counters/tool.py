"""A small command line tool of the usual kind: prints everything about one object as JSON.

Imports nothing but the standard library, so that a child process starts as fast as it can.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

Content = dict[str, int] | int | None


def _content(path: Path) -> Content:
    try:
        text = path.read_text(encoding="utf-8")
        if not text.endswith("\n"):
            return None
        rows = [line.split() for line in text.splitlines()]
        if len(rows) == 1 and len(rows[0]) == 1:
            return int(rows[0][0])
        return {key: int(value) for key, value in rows}
    except (OSError, ValueError):
        return None


def describe(folder: Path) -> str:
    """Everything there is to know about one object."""
    files = {path.name: _content(path) for path in sorted(folder.iterdir())}
    return json.dumps({"name": folder.name, "path": str(folder), "files": files}, indent=2)


if __name__ == "__main__":
    print(describe(Path(sys.argv[1])))
