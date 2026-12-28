"""The usual way with an extension: one compiled call that does all three steps."""

from __future__ import annotations

from experiments.native.per_step_calls.optimized import VectorError
from velopt.native import fused_vectors


def vectors_to_text(data: bytes, *, normalize: bool = False, decimals: int = 6) -> list[str]:
    """From bytes to text without a Python number in between, or in Python without the extension."""
    try:
        return fused_vectors.vectors_to_text(data, normalize=normalize, decimals=decimals)
    except fused_vectors.VectorError as error:
        raise VectorError(str(error)) from None
