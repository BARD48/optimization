"""Lookups by key: a list comprehension over all records against an index of positions."""

from __future__ import annotations

from operator import itemgetter
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.indexing.hash_index import baseline
from velopt.indexing.hash_index.optimized import RecordIndex

Rows = list[dict[str, Any]]
KEY = itemgetter("customer")


def _data(count: int, lookups: int) -> tuple[Rows, list[int]]:
    """Every customer has about five records; one lookup in ten finds nothing."""
    customers = max(1, count // 5)
    rows = [{**row, "customer": row["id"] * 7919 % customers} for row in records(count)]
    return rows, [step * 104729 % (customers + customers // 9 + 1) for step in range(lookups)]


def _scan(data: tuple[Rows, list[int]]) -> list[Rows]:
    rows, wanted = data
    return [baseline.find(rows, KEY, key) for key in wanted]


def _build_and_find(data: tuple[Rows, list[int]]) -> list[Rows]:
    rows, wanted = data
    index = RecordIndex(rows, KEY)
    return [index.find(key) for key in wanted]


def _find(data: tuple[RecordIndex[dict[str, Any]], list[int]]) -> list[Rows]:
    index, wanted = data
    return [index.find(key) for key in wanted]


SUITE = Suite(
    technique="indexing.hash_index",
    variants=(
        Variant("scan", _scan),
        Variant("index, built each time", _build_and_find),
        Variant("index, kept", _find, setup=lambda data: (RecordIndex(data[0], KEY), data[1])),
    ),
    datasets={
        "small": lambda: _data(1_000, 50),
        "medium": lambda: _data(10_000, 50),
        "large": lambda: _data(50_000, 50),
    },
    observe=lambda found: {"records_found": sum(map(len, found))},
    notes="fifty lookups a run",
)
