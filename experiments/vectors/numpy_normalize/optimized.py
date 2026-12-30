"""Normalise lists of floats by way of an array library.

The arithmetic is fast there, but lists have to become an array first, and the array has to become
lists again.
"""

from __future__ import annotations

from collections.abc import Sequence


def normalize_with_numpy(vectors: Sequence[Sequence[float]]) -> list[list[float]]:
    """Return the vectors with Euclidean length one, as lists of floats.

    Vectors of zeros stay as they are. All vectors must have the same length. Each one is divided by
    its largest component first, so that no square overflows or vanishes. The squares are added in
    an order that the library chooses, so the last bits can differ from those of other ways and
    between versions and processors.

    Raises ``ImportError`` without NumPy, and ``ValueError`` for vectors of different lengths, NaN,
    infinities, and components that are not numbers (``bool`` and strings included). Thread-safe.
    """
    import numpy as np

    array = np.asarray(vectors)  # raises ValueError if the lengths differ
    if array.shape == (0,):
        return []
    if array.ndim != 2 or array.dtype.kind not in "fiu":
        raise ValueError("expected vectors of numbers, all of the same length")
    array = array.astype(np.float64)
    largest = np.abs(array).max(axis=1, initial=0.0, keepdims=True)
    if not np.isfinite(largest).all():
        raise ValueError("a component is NaN or infinite")
    array /= np.where(largest == 0, 1.0, largest)
    norms = np.sqrt(np.einsum("ij,ij->i", array, array))[:, np.newaxis]
    array /= np.where(norms == 0, 1.0, norms)
    result: list[list[float]] = array.tolist()
    return result
