"""A file sent as base64 in JSON: built whole, or piece by piece. The bytes go into a hash."""

from __future__ import annotations

import hashlib
import os
import random
import tempfile
from collections.abc import Iterable
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.io.streamed_member import baseline, optimized


def _file(data: bytes) -> Path:
    handle, name = tempfile.mkstemp(suffix=".bin")
    with os.fdopen(handle, "wb") as stream:
        stream.write(data)
    return Path(name)


def _received(pieces: Iterable[bytes]) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    for piece in pieces:
        digest.update(piece)
        size += len(piece)
    return size, digest.hexdigest()


def _whole(path: Path) -> tuple[int, str]:
    document = {"model": "reader", "data": optimized.Member()}
    return _received([baseline.base64_body(document, path.read_bytes())])


def _streamed(path: Path) -> tuple[int, str]:
    document = {"model": "reader", "data": optimized.Member()}
    return _received(optimized.base64_body(document, optimized.Source.from_path(path)))


def _bytes(size: int) -> bytes:
    return random.Random(size).randbytes(size)


SUITE = Suite(
    technique="io.streamed_member",
    variants=(
        Variant("body built whole", _whole, setup=_file, teardown=Path.unlink),
        Variant("member streamed", _streamed, setup=_file, teardown=Path.unlink),
    ),
    datasets={
        "small": lambda: _bytes(200_000),
        "medium": lambda: _bytes(4_000_000),
        "large": lambda: _bytes(24_000_000),
        "tiny": lambda: _bytes(100),
    },
    time_is_secondary=True,
    notes="the figure to read is the Python peak; a 'tiny' member is not worth streaming",
)
