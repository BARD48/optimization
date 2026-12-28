"""Text files of different sizes, written to an archive one by one and by several workers."""

from __future__ import annotations

import io
import random
import tempfile
import zipfile
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.io.parallel_members import baseline, optimized

Members = list[tuple[str, bytes]]


def make_members(count: int, size: int) -> Members:
    """Members of half to one and a half times ``size``, each with a text of its own."""
    pick = random.Random(count)
    page = text(60_000).encode()
    page *= 2 * size // len(page) + 2
    members = []
    for number in range(count):
        start, length = pick.randrange(100_000), pick.randint(size // 2, size * 3 // 2)
        members.append((f"part {number % 3}/{number}.txt", page[start : start + length]))
    return members


def _run(write: Callable[..., None]) -> Callable[[Members], bytes]:
    def run(members: Members) -> bytes:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "out.zip")
            write(target, members)
            return target.read_bytes()

    return run


def same_archive(expected: bytes, result: bytes) -> bool:
    """Read both with ``zipfile``, which checks every checksum, and compare all it says."""

    def facts(data: bytes) -> list[tuple[Any, ...]]:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return [
                (m.filename, m.CRC, m.file_size, m.compress_size, m.date_time, archive.read(m))
                for m in archive.infolist()
            ]

    return facts(expected) == facts(result)


SUITE = Suite(
    technique="io.parallel_members",
    variants=(
        Variant("one by one", _run(baseline.write_archive)),
        Variant("1 worker", _run(partial(optimized.write_archive, workers=1))),
        Variant("4 workers", _run(partial(optimized.write_archive, workers=4))),
    ),
    datasets={
        "small": lambda: make_members(6, 60_000),
        "medium": lambda: make_members(12, 200_000),
        "large": lambda: make_members(16, 500_000),
    },
    equivalent=same_archive,
    observe=lambda data: {"archive_bytes": len(data)},
    notes="4 workers help only as far as processor cores are free",
)
