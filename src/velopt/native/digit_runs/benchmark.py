"""Lists of long and of short numbers, byte by byte and eight bytes at a time."""

from __future__ import annotations

import random

from velopt.bench import Suite, Variant
from velopt.native.digit_runs import baseline, optimized


def _long(count: int) -> bytes:
    pick = random.Random(count)
    return ",".join(str(pick.random()) for _ in range(count)).encode()


def _short(count: int) -> bytes:
    pick = random.Random(count)
    return ",".join(str(pick.randrange(100)) for _ in range(count)).encode()


def _one_regex(data: bytes) -> int:
    return optimized._by_regex(data, b",")


def _bytewise(data: bytes) -> int | None:
    return optimized._native.count_numbers(data, ord(","), False)


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.digit_runs",
    variants=(
        Variant("split and regex", baseline.count_numbers),
        Variant("one regex, no objects", _one_regex),
        Variant("compiled, byte by byte", _bytewise, unavailable=_no_extension),
        Variant("compiled, eight at a time", optimized.count_numbers, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _long(1_000),
        "medium": lambda: _long(30_000),
        "large": lambda: _long(300_000),
        "short_numbers": lambda: _short(300_000),
    },
    observe=lambda count: {"numbers": count},
    notes="in 'short_numbers' no run of digits is longer than two, so the wide step does not help",
)
