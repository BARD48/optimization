"""Text files and compressed pictures packed into one archive, which is written to a file.

The file stands for the connection. It is then opened and every member is checked, in both
variants, so that check is part of the time.
"""

from __future__ import annotations

import random
import tempfile
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.io.streamed_archive.baseline import zip_whole
from velopt.io.streamed_archive.optimized import iter_zip

Members = list[tuple[str, Path]]
Folder = tempfile.TemporaryDirectory[str]


@dataclass(frozen=True)
class Outcome:
    #: Name, size and checksum of each member, read back from the archive.
    members: list[tuple[str, int, int]]
    archive_bytes: int
    largest_piece: int


def _start(size: int) -> tuple[Folder, Members]:
    """Eight files of ``size`` bytes: four texts and four that no longer compress."""
    folder = Folder()
    pick = random.Random(size)
    sample = text(20_000).encode()
    members = []
    for number in range(8):
        name = f"part-{number}.{'jpg' if number % 2 else 'txt'}"
        repeated = (sample * (size // len(sample) + 1))[:size]
        content = pick.randbytes(size) if number % 2 else repeated
        path = Path(folder.name) / name
        path.write_bytes(content)
        members.append((name, path))
    return folder, members


def _stop(prepared: tuple[Folder, Members]) -> None:
    prepared[0].cleanup()


def _with(
    pack: Callable[[Members], Iterable[bytes]],
) -> Callable[[tuple[Folder, Members]], Outcome]:
    def run(prepared: tuple[Folder, Members]) -> Outcome:
        folder, members = prepared
        path, largest = Path(folder.name) / "archive", 0
        with open(path, "wb") as sent:
            for piece in pack(members):
                largest = max(largest, len(piece))
                sent.write(piece)
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError("a member is damaged")
            found = [(info.filename, info.file_size, info.CRC) for info in archive.infolist()]
        return Outcome(found, path.stat().st_size, largest)

    return run


SUITE = Suite(
    technique="io.streamed_archive",
    variants=(
        Variant(
            "whole in memory",
            _with(lambda members: [zip_whole(members)]),
            setup=_start,
            teardown=_stop,
        ),
        Variant("while sending", _with(iter_zip), setup=_start, teardown=_stop),
        Variant(
            "while sending, compress all",
            _with(lambda members: iter_zip(members, stored=())),
            setup=_start,
            teardown=_stop,
        ),
    ),
    datasets={
        "small": lambda: 50_000,
        "medium": lambda: 500_000,
        "large": lambda: 1_500_000,
    },
    equivalent=lambda expected, result: expected.members == result.members,
    observe=lambda result: {
        "archive_bytes": result.archive_bytes,
        "largest_piece": result.largest_piece,
    },
    notes="the gain is the peak of memory; the first byte leaves after one piece, not at the end",
)
