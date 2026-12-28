"""The usual way: read the stored vector into floats, and write the floats as text again."""

from __future__ import annotations

import json
import math


def copy_vector_text(text: str, *, dims: int | None = None) -> str:
    """Return the text of the same vector, written anew."""
    vector = json.loads(text)
    if not isinstance(vector, list) or not vector:
        raise ValueError("the text is not a vector")
    if dims is not None and len(vector) != dims:
        raise ValueError(f"expected {dims} components, got {len(vector)}")
    if not all(type(value) in (int, float) and math.isfinite(value) for value in vector):
        raise ValueError("a component is not a finite number")
    return "[" + ",".join(repr(float(value)) for value in vector) + "]"
