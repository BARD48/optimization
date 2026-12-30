"""Stored vectors that are only copied: read and written again, or checked and passed on."""

from __future__ import annotations

from collections.abc import Callable

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.vectors.pass_stored_text import baseline, optimized


def _rows(count: int, dims: int) -> list[str]:
    return ["[" + ",".join(map(repr, vector)) + "]" for vector in vectors(count, dims)]


def _copy(copy: Callable[[str], str]) -> Callable[[list[str]], list[str]]:
    return lambda rows: [copy(row) for row in rows]


SUITE = Suite(
    technique="vectors.pass_stored_text",
    variants=(
        Variant("read, write again", _copy(baseline.copy_vector_text)),
        Variant("check, pass on", _copy(optimized.copy_vector_text)),
    ),
    datasets={
        "small": lambda: _rows(4, 768),
        "medium": lambda: _rows(100, 1024),
        "large": lambda: _rows(500, 1536),
    },
    notes="the rows hold the shortest exact digits, so that writing them again changes nothing",
)
