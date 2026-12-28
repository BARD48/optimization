"""Archives of very different contents: how often is the lane wrong, and what does asking cost?"""

from __future__ import annotations

import io
import random
import zipfile
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.concurrency.cost_estimate.baseline import SizeModel
from velopt.concurrency.cost_estimate.optimized import CostModel

#: Above this many unpacked bytes a job belongs in the heavy lane.
HEAVY = 200_000


@dataclass(frozen=True)
class Outcome:
    checksums: list[int]
    misjudged: int
    correction: float


def _archive(pick: random.Random, words: bytes) -> bytes:
    """Noise that does not shrink, text that does, or a table of zeros that nearly vanishes."""
    size = int(10 ** pick.uniform(3, 6))
    kind = pick.choice(("noise", "text", "text", "zeros"))
    if kind == "noise":
        body = pick.randbytes(size)
    elif kind == "text":
        body = (words * (size // len(words) + 1))[:size]
    else:
        body = b"0;" * (size // 2)
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("body", body)
    return packed.getvalue()


def _archives(count: int) -> list[bytes]:
    pick, words = random.Random(count), text(20_000).encode()
    return [_archive(pick, words) for _ in range(count)]


def _size(data: bytes) -> Mapping[str, float]:
    return {"bytes": len(data)}


def _directory(data: bytes) -> Mapping[str, float]:
    """The unpacked size, from the directory at the archive's end. Nothing is unpacked."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {"unpacked": sum(entry.file_size for entry in archive.infolist())}


def _unpack(data: bytes) -> tuple[int, int]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        body = archive.read("body")
    return zlib.crc32(body), len(body)


def _variant(
    make: Callable[[], Any], drivers: Callable[[bytes], Mapping[str, float]]
) -> Callable[[list[bytes]], Outcome]:
    def run(archives: list[bytes]) -> Outcome:
        model, checksums, misjudged = make(), [], 0
        for data in archives:
            estimate = model.estimate(drivers(data))
            checksum, actual = _unpack(data)
            model.learn(estimate, actual)
            checksums.append(checksum)
            misjudged += estimate.heavy != (actual > HEAVY)
        return Outcome(checksums, misjudged, getattr(model, "correction", 1.0))

    return run


SUITE = Suite(
    technique="concurrency.cost_estimate",
    variants=(
        # Text shrinks to about a third, so this is a fair limit for a guess by size.
        Variant("by size in bytes", _variant(lambda: SizeModel(HEAVY / 3), _size)),
        Variant(
            "by unpacked size",
            _variant(lambda: CostModel({"unpacked": 1.0}, threshold=HEAVY), _directory),
        ),
        Variant(
            "weight wrong, learning",
            _variant(lambda: CostModel({"unpacked": 0.4}, threshold=HEAVY), _directory),
        ),
    ),
    datasets={
        "small": lambda: _archives(15),
        "medium": lambda: _archives(80),
        "large": lambda: _archives(300),
    },
    equivalent=lambda expected, result: expected.checksums == result.checksums,
    observe=lambda outcome: {
        "misjudged": outcome.misjudged,
        "correction": round(outcome.correction, 2),
    },
    time_is_secondary=True,
    notes="misjudged jobs would have gone to the wrong lane; the time includes reading the driver",
)
