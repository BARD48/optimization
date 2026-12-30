"""A list of floats against a buffer of doubles, read by Python and by compiled code."""

from __future__ import annotations

from array import array

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.native.buffer_input import baseline, optimized


def _packed(numbers: list[float]) -> array:
    return array("d", numbers)


def _pack_and_call(numbers: list[float]) -> float:
    return optimized.sum_of_squares(array("d", numbers))


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.buffer_input",
    variants=(
        Variant("python, list", baseline.sum_of_squares),
        Variant("python, buffer", optimized._in_python, setup=_packed),
        Variant("native, list", baseline.native_from_list, unavailable=_no_extension),
        Variant(
            "native, buffer", optimized.sum_of_squares, setup=_packed, unavailable=_no_extension
        ),
        Variant("native, list packed first", _pack_and_call, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: vectors(1, 50_000)[0],
        "medium": lambda: vectors(1, 500_000)[0],
        "large": lambda: vectors(1, 2_000_000)[0],
    },
    notes="'packed first' also pays for turning the list into an array in every call",
)
