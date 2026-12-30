"""Lists of long and of short numbers: byte by byte, in words of eight bytes, and both in turn."""

from __future__ import annotations

import random

from velopt.bench import Suite, Variant
from velopt.native.digit_runs import baseline, optimized


def _long(count: int) -> bytes:
    pick = random.Random(count)
    return ",".join(str(pick.random()) for _ in range(count)).encode()


def _six_decimals(count: int) -> bytes:
    pick = random.Random(count)
    return ",".join(f"{pick.gauss(0, 0.1):.6f}" for _ in range(count)).encode()


def _identifiers(count: int) -> bytes:
    pick = random.Random(count)
    return ",".join(str(pick.randrange(10**31, 10**32)) for _ in range(count)).encode()


def _short(count: int) -> bytes:
    pick = random.Random(count)
    return ",".join(str(pick.randrange(100)) for _ in range(count)).encode()


def _one_regex(data: bytes) -> int:
    return optimized._by_regex(data, b",")


def _bytewise(data: bytes) -> int | None:
    return optimized._native.count_numbers(data, ord(","), "bytes")


def _wordwise(data: bytes) -> int | None:
    return optimized._native.count_numbers(data, ord(","), "words")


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
        Variant("compiled, only words", _wordwise, unavailable=_no_extension),
        Variant("compiled, bytes then words", optimized.count_numbers, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _long(1_000),
        "medium": lambda: _long(30_000),
        "large": lambda: _long(300_000),
        "identifiers": lambda: _identifiers(100_000),
        "six_decimals": lambda: _six_decimals(300_000),
        "short_numbers": lambda: _short(300_000),
    },
    observe=lambda count: {"numbers": count},
    notes="floats printed in full, identifiers of 32 digits, floats with 6 decimals, and in "
    "'short_numbers' one or two digits, where words can only lose",
)
