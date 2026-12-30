"""List a folder of files and open a few of them."""

from __future__ import annotations

import random
import shutil
import tempfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory._held import held_bytes
from velopt.memory.lazy_bodies import baseline, optimized


@dataclass(frozen=True)
class Shape:
    files: int
    body_bytes: int


def _write(shape: Shape) -> Path:
    folder, pick = Path(tempfile.mkdtemp(prefix="velopt_")), random.Random(shape.files)
    for number in range(shape.files):
        (folder / f"{number:04}.bin").write_bytes(pick.randbytes(shape.body_bytes))
    return folder


def _use(open_folder: Callable[[Path], Any]) -> Callable[[Path], dict[str, Any]]:
    def run(folder: Path) -> dict[str, Any]:
        bodies = open_folder(folder)
        listing = [(info.name, info.size) for info in bodies]
        opened = [listing[at][0] for at in (0, len(listing) // 2, -1, 0)]
        checksums = [zlib.crc32(bodies.read(name)) for name in opened]
        return {"listing": listing, "checksums": checksums, "bodies": bodies}

    return run


def _same(expected: dict[str, Any], result: dict[str, Any]) -> bool:
    return all(expected[key] == result[key] for key in ("listing", "checksums"))


SUITE = Suite(
    technique="memory.lazy_bodies",
    variants=(
        Variant("read all", _use(baseline.FullBodies), _write, shutil.rmtree),
        Variant("read on demand", _use(optimized.LazyBodies), _write, shutil.rmtree),
    ),
    datasets={
        "small": lambda: Shape(20, 1 << 16),
        "medium": lambda: Shape(100, 1 << 18),
        "large": lambda: Shape(250, 1 << 18),
    },
    equivalent=_same,
    observe=lambda result: {"held_bytes": held_bytes(result["bodies"])},
    notes="each run lists all files and opens three; held_bytes includes the bodies kept",
)
