"""The usual way: the vectors travel as decimal text in JSON."""

from __future__ import annotations

import json
import math
from collections.abc import Sequence


def pack_vectors(vectors: Sequence[Sequence[float]]) -> bytes:
    """Return the vectors as JSON. The digits are the shortest that read back exactly."""
    return json.dumps(vectors, separators=(",", ":"), allow_nan=False).encode()


def unpack_vectors(payload: bytes) -> list[list[float]]:
    """Read the vectors back and check their shape."""
    vectors = json.loads(payload)
    if not isinstance(vectors, list) or any(
        not isinstance(vector, list) or len(vector) != len(vectors[0]) for vector in vectors
    ):
        raise ValueError("not a list of vectors of the same length")
    if not all(type(value) is float and math.isfinite(value) for row in vectors for value in row):
        raise ValueError("a component is not a finite float")
    return vectors
