"""The usual way: a text search for calls that are known to be slow."""

from __future__ import annotations

import re

_OPENS = re.compile(r"^(\s*)(?:async )?with .*\btransaction\(")
_SUSPECT = re.compile(r"\b(?:asyncio\.sleep|time\.sleep|requests\.|httpx\.|urlopen)")


def grep_waits(source: str) -> list[int]:
    """The lines that look slow and are indented below a line that opens a transaction."""
    found: list[int] = []
    depth: int | None = None
    for number, line in enumerate(source.splitlines(), 1):
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if depth is not None and indent <= depth:
            depth = None
        if depth is not None and _SUSPECT.search(line):
            found.append(number)
        opened = _OPENS.match(line)
        if opened and depth is None:
            depth = len(opened[1])
    return found
