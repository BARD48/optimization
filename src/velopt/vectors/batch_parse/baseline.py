"""The usual way: decode one text after the other and look at each component."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable


def parse_vector_batch(
    texts: Iterable[str | bytes], *, count: int | None = None, dims: int | None = None
) -> list[list[float]]:
    """Decode one JSON array of numbers from each text and return them as lists of floats."""
    vectors: list[list[float]] = []
    for position, text in enumerate(texts):
        try:
            value = json.loads(text if isinstance(text, str) else str(text, "utf-8"))
        except ValueError as error:
            raise ValueError(f"vector {position}: {error}") from None
        if not isinstance(value, list):
            raise ValueError(f"vector {position}: expected a list of numbers")
        vector = []
        for component in value:
            if isinstance(component, bool) or not isinstance(component, int | float):
                raise ValueError(f"vector {position}: a component is not a number")
            try:
                number = float(component)
            except OverflowError:
                number = math.inf
            if not math.isfinite(number):
                raise ValueError(f"vector {position}: a component is not finite")
            vector.append(number)
        if dims is None:
            dims = len(vector)
        if len(vector) != dims:
            raise ValueError(f"vector {position}: {len(vector)} components, expected {dims}")
        vectors.append(vector)
    if count is not None and len(vectors) != count:
        raise ValueError(f"expected {count} vectors, got {len(vectors)}")
    return vectors
