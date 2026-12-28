"""Five separate steps, the same with one step exchanged at a time, and everything in one pass."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import vector_answer
from velopt.vectors.fused_pipeline import baseline, optimized
from velopt.vectors.fused_pipeline.baseline import Vectors

#: An answer, and how many components to keep.
Case = tuple[bytes, int | None]


def _place(items: list[dict[str, Any]]) -> Vectors:
    """Only the ordering step: put each vector at its index instead of sorting."""
    placed: list[Any] = [None] * len(items)
    for item in items:
        index = item["index"]
        if not 0 <= index < len(placed) or placed[index] is not None:
            raise optimized.VectorError("the indexes are not 0, 1, 2, ...")
        placed[index] = item["vector"]
    return placed


def _one_template(vectors: Vectors, decimals: int) -> list[str]:
    """Only the writing step: one format template for a whole vector."""
    template = "[" + ",".join([f"%.{decimals}f"] * len(vectors[0])) + "]"
    return [template % tuple(vector) for vector in vectors]


def _steps(**exchanged: Any) -> Callable[[Case], list[str]]:
    def run(case: Case) -> list[str]:
        data, dims = case
        return baseline.vectors_to_text(data, dims=dims, normalize=True, **exchanged)

    return run


def _fused(case: Case) -> list[str]:
    return optimized.vectors_to_text(case[0], dims=case[1], normalize=True)


SUITE = Suite(
    technique="vectors.fused_pipeline",
    variants=(
        Variant("step by step", _steps()),
        Variant("steps, placed by index", _steps(order=_place)),
        Variant("steps, one template", _steps(write=_one_template)),
        Variant("one pass", _fused),
    ),
    datasets={
        "small": lambda: (vector_answer(8, 256), None),
        "single": lambda: (vector_answer(1, 1024), None),
        "medium": lambda: (vector_answer(64, 768), None),
        "cut": lambda: (vector_answer(64, 1024), 256),
        "large": lambda: (vector_answer(256, 1024), None),
    },
    notes="'single' is one vector; 'cut' keeps 256 of 1024 components; the others keep all",
)
