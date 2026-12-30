"""Documents with a base64 member: written by the serializer, or joined in."""

from __future__ import annotations

import base64
import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.serialization.prepared_parts import baseline, optimized

Parts = tuple[list[bytes], Any]


def _parts(count: int, size: int) -> Parts:
    pick = random.Random(size)
    files = [base64.b64encode(pick.randbytes(size)) for _ in range(count)]
    return files, records(5)


def _document(join: Callable[..., bytes]) -> Callable[[Parts], bytes]:
    def run(parts: Parts) -> bytes:
        files, rows = parts
        # Building ``Prepared`` belongs to the work: it is where the check for escapes happens.
        members = [{"type": "file", "data": optimized.Prepared(data)} for data in files]
        return join({"rows": rows, "files": members})

    return run


def _serializer(parts: Parts) -> bytes:
    files, rows = parts
    members = [{"type": "file", "data": data.decode("ascii")} for data in files]
    return baseline.join_document({"rows": rows, "files": members})


SUITE = Suite(
    technique="serialization.prepared_parts",
    variants=(
        Variant("serializer writes all", _serializer),
        Variant("large members joined", _document(optimized.join_document)),
    ),
    datasets={
        "small": lambda: _parts(2, 150_000),
        "medium": lambda: _parts(4, 2_000_000),
        "large": lambda: _parts(8, 6_000_000),
        "tiny": lambda: _parts(4, 100),
    },
    notes="both ways start from base64 bytes; 'tiny' members are not worth joining",
)
