"""The usual way: read the whole file, take it apart, parse line by line."""

from __future__ import annotations

import json
from pathlib import Path
from typing import NoReturn

from velopt.serialization.size_switched_check.optimized import LinesVerdict


def _refuse(name: str) -> NoReturn:
    raise ValueError(f"{name} is not JSON")


def check_whole(path: Path) -> LinesVerdict:
    """The file and the list of its lines are in memory, whatever the size."""
    lines = path.read_bytes().decode("utf-8").removesuffix("\n").split("\n")
    for number, line in enumerate(lines, 1):
        try:
            json.loads(line, parse_constant=_refuse)
        except json.JSONDecodeError as error:
            return LinesVerdict(number - 1, error.msg, number, error.pos + 1)
    return LinesVerdict(len(lines))
