"""Reading a file whole against copying it in blocks. Look at the peak of memory first."""

from __future__ import annotations

import random
import tempfile
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.io.chunked_copy import baseline, optimized

Folder = tempfile.TemporaryDirectory[str]


def _checksum(path: Path) -> int:
    value = 0
    with open(path, "rb") as file:
        while piece := file.read(1 << 18):
            value = zlib.crc32(piece, value)
    return value


def _write(data: bytes) -> Folder:
    folder = Folder()
    (Path(folder.name) / "source").write_bytes(data)
    return folder


def _copy(copy: Callable[..., Any]) -> Callable[[Folder], tuple[Any, int]]:
    def run(folder: Folder) -> tuple[Any, int]:
        source, target = Path(folder.name) / "source", Path(folder.name) / "target"
        with open(source, "rb") as file:
            result = copy(file, target, limit=1 << 30)
        return result, _checksum(target)

    return run


SUITE = Suite(
    technique="io.chunked_copy",
    variants=tuple(
        Variant(name, _copy(copy), setup=_write, teardown=Folder.cleanup)
        for name, copy in (
            ("read whole", baseline.copy_stream),
            ("in blocks", optimized.copy_stream),
        )
    ),
    datasets={
        "small": lambda: random.Random(1).randbytes(1 << 20),
        "medium": lambda: random.Random(2).randbytes(1 << 24),
        "large": lambda: random.Random(3).randbytes(1 << 27),
    },
    observe=lambda result: {"stored_bytes": result[0].size},
    notes="compares size, digest and a checksum of the file written; the gain is the peak memory",
)
