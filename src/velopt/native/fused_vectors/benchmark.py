"""An answer to vector text: step by step, in one Python pass, and in one native call."""

from __future__ import annotations

from velopt.bench import Suite, Variant
from velopt.bench.data import vector_answer
from velopt.native.fused_vectors import baseline, optimized

#: An answer, and how many components to keep.
Case = tuple[bytes, int | None]


def _steps(case: Case) -> list[str]:
    return baseline.vectors_to_text(case[0], dims=case[1], normalize=True)


def _one_python_pass(case: Case) -> list[str]:
    from velopt.vectors.fused_pipeline.optimized import vectors_to_text

    return vectors_to_text(case[0], dims=case[1], normalize=True)


def _native_call(case: Case) -> list[str]:
    return optimized.vectors_to_text(case[0], dims=case[1], normalize=True)


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.fused_vectors",
    variants=(
        Variant("python, step by step", _steps),
        Variant("python, one pass", _one_python_pass),
        Variant("native, one call", _native_call, unavailable=_no_extension),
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
