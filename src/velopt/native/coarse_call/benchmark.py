"""Short rows and long rows, crossing into compiled code for each row or once for all."""

from __future__ import annotations

from array import array

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.native.coarse_call import baseline, optimized

Case = tuple[memoryview, memoryview]


def _case(rows: int, width: int) -> Case:
    matrix = array("d", (value for row in vectors(rows, width) for value in row))
    return memoryview(matrix), memoryview(array("d", vectors(1, width, seed=2)[0]))


def _row_by_row(one_row: baseline.OneRow):  # type: ignore[no-untyped-def]
    def run(case: Case) -> list[float]:
        return baseline.dot_many(*case, one_row)

    return run


def _python_batch(case: Case) -> list[float]:
    return optimized._in_python(*case)


def _native_batch(case: Case) -> list[float]:
    return optimized.dot_many(*case)


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.coarse_call",
    variants=(
        Variant("python, a call per row", _row_by_row(baseline.python_row)),
        Variant("python, one call", _python_batch),
        Variant(
            "native, a call per row", _row_by_row(baseline.native_row), unavailable=_no_extension
        ),
        Variant("native, one call", _native_batch, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _case(2000, 8),
        "medium": lambda: _case(20_000, 8),
        "large": lambda: _case(60_000, 8),
        "long_rows": lambda: _case(300, 2048),
    },
    notes="compare the two native variants: with 'long_rows' the number of calls hardly matters",
)
