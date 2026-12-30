"""One fused call against three calls with lists of floats in between."""

from __future__ import annotations

from experiments.native.per_step_calls import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.data import vector_answer


def _python_steps(data: bytes) -> list[str]:
    return optimized._python_steps(data, True, 6)


def _fused(data: bytes) -> list[str]:
    return baseline.vectors_to_text(data, normalize=True)


def _three_calls(data: bytes) -> list[str]:
    return optimized.vectors_to_text_by_steps(data, normalize=True)


def _no_extension() -> str | None:
    if optimized._native is not None:
        return None
    return "the compiled extension velopt._native is not installed"


SUITE = Suite(
    technique="native.per_step_calls",
    variants=(
        Variant("fused", _fused),
        Variant("python, three steps", _python_steps),
        Variant("native, three calls", _three_calls, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: vector_answer(8, 256),
        "medium": lambda: vector_answer(64, 768),
        "large": lambda: vector_answer(256, 1024),
    },
    notes="'fused' is one native call where the extension is installed, else one Python function",
)
