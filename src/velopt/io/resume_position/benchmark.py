"""A log that grows while its reader is restarted several times."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.io.resume_position.baseline import ForgetfulReader
from velopt.io.resume_position.optimized import PositionedReader

RESTARTS = 8
Folder = tempfile.TemporaryDirectory[str]
Prepared = tuple[Folder, list[bytes]]


@dataclass(frozen=True)
class Outcome:
    #: The lines a receiver keeps that drops what it has seen before.
    kept: list[bytes]
    delivered: int


def _lines(count: int) -> list[bytes]:
    return [f"{row['id']} {row['name']} {row['note']}".encode() for row in records(count)]


def _with(
    make: Callable[[Path], ForgetfulReader | PositionedReader],
) -> Callable[[Prepared], Outcome]:
    def run(prepared: Prepared) -> Outcome:
        folder, lines = prepared
        path = Path(folder.name) / "app.log"
        for old in Path(folder.name).iterdir():
            old.unlink()
        kept: dict[bytes, None] = {}
        delivered = 0
        step = len(lines) // RESTARTS
        for start in range(0, len(lines), step):
            with open(path, "ab") as log:
                log.writelines(line + b"\n" for line in lines[start : start + step])
            reader = make(path)  # the process was started again
            while batch := reader.read():
                delivered += len(batch)
                kept.update(dict.fromkeys(batch))
                reader.commit()
        return Outcome(list(kept), delivered)

    return run


def _start(lines: list[bytes]) -> Prepared:
    return Folder(), lines


SUITE = Suite(
    technique="io.resume_position",
    variants=(
        Variant(
            "from the beginning",
            _with(ForgetfulReader),
            setup=_start,
            teardown=lambda prepared: prepared[0].cleanup(),
        ),
        Variant(
            "from the saved position",
            _with(lambda path: PositionedReader(path, path.with_suffix(".position"))),
            setup=_start,
            teardown=lambda prepared: prepared[0].cleanup(),
        ),
    ),
    datasets={
        "small": lambda: _lines(4_000),
        "medium": lambda: _lines(40_000),
        "large": lambda: _lines(120_000),
    },
    equivalent=lambda expected, result: expected.kept == result.kept,
    observe=lambda result: {"lines_delivered": result.delivered, "lines_kept": len(result.kept)},
    notes="each commit is forced to the disk with fsync, which a small file cannot earn back",
)
