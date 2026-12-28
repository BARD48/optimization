"""Ordinary archives, to see what the guard costs, and one that expands far beyond its size."""

from __future__ import annotations

import io
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.archive_guard import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    """Names and contents of the ordinary archive; bytes the hostile one brought to the disk."""

    files: dict[str, bytes]
    hostile_bytes: int


@dataclass(frozen=True)
class Upload:
    ordinary: bytes
    hostile: bytes


def packed(members: dict[str, bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return output.getvalue()


def _upload(files: int, words: int, zeros: int) -> Upload:
    members = {f"part{n % 3}/page{n}.txt": text(words, n).encode() for n in range(files)}
    return Upload(packed(members), packed({"zeros.bin": bytes(zeros)}))


def _size(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())


def _with(extract: Callable[..., list[Path]]) -> Callable[[Upload], Outcome]:
    def run(upload: Upload) -> Outcome:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            written = extract(io.BytesIO(upload.ordinary), folder / "ordinary")
            files = {
                path.relative_to(folder / "ordinary").as_posix(): path.read_bytes()
                for path in written
            }
            try:
                extract(io.BytesIO(upload.hostile), folder / "hostile")
            except optimized.ArchiveError:
                return Outcome(files, 0)
            return Outcome(files, _size(folder / "hostile"))

    return run


SUITE = Suite(
    technique="documents.archive_guard",
    variants=(
        Variant("extractall", _with(baseline.extract_archive)),
        Variant("guarded", _with(optimized.extract_archive)),
    ),
    datasets={
        "small": lambda: _upload(3, 500, 2_000_000),
        "medium": lambda: _upload(20, 5_000, 20_000_000),
        "large": lambda: _upload(30, 10_000, 60_000_000),
    },
    equivalent=lambda expected, result: expected.files == result.files != {},
    observe=lambda outcome: {"hostile_bytes": outcome.hostile_bytes},
    time_is_secondary=True,
    notes="hostile_bytes: what the expanding archive could put on the disk",
)
