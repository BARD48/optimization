"""Pure Python against NumPy: with lists on both sides, and with arrays that are there already."""

from __future__ import annotations

import math
from importlib.util import find_spec
from typing import Any

from experiments.vectors.numpy_normalize import baseline, optimized
from velopt.bench import Suite, Variant
from velopt.bench.data import vectors


def _no_numpy() -> str | None:
    return None if find_spec("numpy") else "NumPy is not installed"


def _to_array(batch: list[list[float]]) -> Any:
    import numpy as np

    return np.asarray(batch)


def _arrays(array: Any) -> Any:
    """Only the arithmetic: no list is made or read."""
    import numpy as np

    return array / np.sqrt(np.einsum("ij,ij->i", array, array))[:, np.newaxis]


def _close(expected: list[list[float]], result: Any) -> bool:
    rows = result if isinstance(result, list) else result.tolist()
    return len(expected) == len(rows) and all(
        math.isclose(a, b, rel_tol=1e-12)
        for before, after in zip(expected, rows, strict=True)
        for a, b in zip(before, after, strict=True)
    )


SUITE = Suite(
    technique="vectors.numpy_normalize",
    variants=(
        Variant("math.hypot, lists", baseline.normalize_pure),
        Variant("numpy, lists", optimized.normalize_with_numpy, unavailable=_no_numpy),
        Variant("numpy, arrays", _arrays, setup=_to_array, unavailable=_no_numpy),
    ),
    datasets={
        "small": lambda: vectors(16, 512),
        "medium": lambda: vectors(200, 1024),
        "large": lambda: vectors(1500, 1536),
        "single": lambda: vectors(1, 1024),
    },
    equivalent=_close,
    notes="'numpy, arrays' starts and ends with an array; equal within 1e-12",
)
