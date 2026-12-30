"""Threads over Python code, no threads, and threads over compiled code."""

from __future__ import annotations

from velopt.bench import Suite, Variant
from velopt.bench.data import vector_answer
from velopt.native.decline_to_python.optimized import native_function
from velopt.native.parallel_batches import baseline, optimized
from velopt.vectors.fused_pipeline.optimized import vectors_to_text

WORKERS = 4
Texts = list[list[str]]

_compiled = native_function("vectors_to_text")


def _python(answer: bytes) -> list[str]:
    return vectors_to_text(answer, normalize=True)


def _native(answer: bytes) -> list[str] | None:
    return _compiled(answer, None, True, 6) if _compiled else None


def _threads_over_python(answers: list[bytes]) -> Texts:
    return baseline.map_batches(_python, answers, workers=WORKERS)


def _python_in_a_row(answers: list[bytes]) -> Texts:
    return optimized.map_batches(None, _python, answers)


def _native_in_a_row(answers: list[bytes]) -> Texts:
    return optimized.map_batches(_native, _python, answers, workers=1)


def _threads_over_native(answers: list[bytes]) -> Texts:
    return optimized.map_batches(_native, _python, answers, workers=WORKERS)


def _no_extension() -> str | None:
    return None if _compiled else "the compiled extension velopt._native is not installed"


def _answers(count: int, vectors: int, width: int) -> list[bytes]:
    return [vector_answer(vectors, width, seed=seed) for seed in range(count)]


SUITE = Suite(
    technique="native.parallel_batches",
    variants=(
        Variant("threads over python", _threads_over_python),
        Variant("python, in a row", _python_in_a_row),
        Variant("native, in a row", _native_in_a_row, unavailable=_no_extension),
        Variant("threads over native", _threads_over_native, unavailable=_no_extension),
    ),
    datasets={
        "small": lambda: _answers(4, 8, 128),
        "medium": lambda: _answers(8, 32, 512),
        "large": lambda: _answers(16, 64, 768),
    },
    notes="four workers; compare wall time and CPU time: threads save the first, not the second",
)
