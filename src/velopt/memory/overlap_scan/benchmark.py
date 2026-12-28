"""Look for a marker at the start, at the end, and one that is not there, in gzip data."""

from __future__ import annotations

import gzip
import io
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.memory.overlap_scan import baseline, optimized

MARKER = b"<<the marker>>"


def _files(words: int) -> list[bytes]:
    body = text(words, words).encode()
    return [gzip.compress(data, 1) for data in (MARKER + body, body + MARKER, body)]


def _use(contains: Callable[..., bool]) -> Callable[[list[bytes]], list[dict[str, Any]]]:
    def run(files: list[bytes]) -> list[dict[str, Any]]:
        found = []
        for data in files:
            source = io.BytesIO(data)
            answer = contains(source, MARKER, compression="gzip")
            found.append({"answer": answer, "read": source.tell()})
        return found

    return run


SUITE = Suite(
    technique="memory.overlap_scan",
    variants=(
        Variant("decompress all", _use(baseline.contains_marker)),
        Variant("block by block", _use(optimized.contains_marker)),
    ),
    datasets={
        "small": lambda: _files(50_000),
        "medium": lambda: _files(500_000),
        "large": lambda: _files(1_500_000),
    },
    equivalent=lambda expected, result: (
        [one["answer"] for one in expected] == [one["answer"] for one in result]
    ),
    observe=lambda result: dict(
        zip(("read_first", "read_last", "read_absent"), (r["read"] for r in result), strict=True)
    ),
    notes="read_* are compressed bytes read when the marker is first, last or absent",
)
