"""There and back: decimal text against packed numbers of 8, 4 and 2 bytes."""

from __future__ import annotations

import struct
from collections.abc import Callable
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.packed_transport import baseline, optimized

Batch = list[list[float]]


class Trip(NamedTuple):
    """What arrived, how it was stored, and how many bytes travelled."""

    vectors: Batch
    kind: str
    size: int


def _text(batch: Batch) -> Trip:
    payload = baseline.pack_vectors(batch)
    return Trip(baseline.unpack_vectors(payload), "f8", len(payload))


def _packed(kind: str, as_text: bool = False) -> Callable[[Batch], Trip]:
    def run(batch: Batch) -> Trip:
        payload = optimized.pack_vectors(batch, kind=kind, as_text=as_text)
        return Trip(optimized.unpack_vectors(payload, as_text=as_text), kind, len(payload))

    return run


def same_after_rounding(expected: Trip, result: Trip) -> bool:
    """Each component is what the original becomes when it is rounded once to the stored type."""
    one = struct.Struct("<" + optimized.KINDS[result.kind])
    return len(expected.vectors) == len(result.vectors) and all(
        [one.unpack(one.pack(value))[0] for value in before] == after
        for before, after in zip(expected.vectors, result.vectors, strict=True)
    )


SUITE = Suite(
    technique="vectors.packed_transport",
    variants=(
        Variant("JSON text", _text),
        Variant("f8", _packed("f8")),
        Variant("f4", _packed("f4")),
        Variant("f4, Base64", _packed("f4", as_text=True)),
        Variant("f2", _packed("f2")),
    ),
    datasets={
        "small": lambda: vectors(8, 512),
        "medium": lambda: vectors(100, 1024),
        "large": lambda: vectors(600, 1536),
    },
    equivalent=same_after_rounding,
    observe=lambda trip: {"payload_bytes": trip.size},
    notes="JSON text and f8 are exact; f4 and f2 must equal the original rounded once",
)
