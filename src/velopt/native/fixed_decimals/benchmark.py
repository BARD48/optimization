"""One format call for each number, one for all, and compiled code."""

from __future__ import annotations

from array import array

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.native.fixed_decimals import baseline, optimized


def _numbers(count: int) -> array:
    return array("d", vectors(1, count)[0])


def _python_template(values: array) -> str:
    return optimized._in_python(values, 6, ",")


def _native_call(values: array) -> str:
    return optimized.format_fixed(values)


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.fixed_decimals",
    variants=(
        Variant("python, one by one", baseline.format_fixed),
        Variant("python, one template", _python_template),
        Variant("native, one call", _native_call, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _numbers(10_000),
        "medium": lambda: _numbers(100_000),
        "large": lambda: _numbers(800_000),
    },
    notes="six decimals, numbers around zero",
)
