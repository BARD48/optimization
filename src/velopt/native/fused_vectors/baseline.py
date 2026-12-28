"""The usual way: parse, order, cut, normalise and write, each step over all vectors."""

from __future__ import annotations

import json
import math
from typing import Any

from velopt.native.fused_vectors.optimized import VectorError


def _refuse(name: str) -> None:
    raise VectorError(f"{name} is not a number a vector can hold")


def parse(data: bytes | bytearray) -> list[list[Any]]:
    """Decode the answer, check every item and return the vectors in index order."""
    try:
        document = json.loads(str(data, "utf-8"), parse_constant=_refuse)
        items = sorted(document["items"], key=lambda item: item["index"])
        vectors = [item["vector"] for item in items]
        indexes = [item["index"] for item in items]
    except VectorError:
        raise
    except (ValueError, RecursionError, LookupError, TypeError, AttributeError) as error:
        raise VectorError(f"the answer does not hold numbered vectors: {error!r}") from None
    if not isinstance(document["items"], list) or any(type(index) is not int for index in indexes):
        raise VectorError("the items are not a list with whole numbers as indexes")
    if indexes != list(range(len(items))):
        raise VectorError("the indexes are not 0, 1, 2, ...")
    for vector in vectors:
        if type(vector) is not list or not vector or len(vector) != len(vectors[0]):
            raise VectorError("the vectors are empty or of different lengths")
        if any(type(value) not in (int, float) for value in vector):
            raise VectorError("a component is not a number")
    return vectors


def cut(vectors: list[list[Any]], dims: int | None) -> list[list[float]]:
    """Keep the first ``dims`` components, as finite floats."""
    if vectors and dims is not None and dims > len(vectors[0]):
        raise VectorError(f"the vectors have fewer than {dims} components")
    try:
        kept = [[float(value) for value in vector[:dims]] for vector in vectors]
    except OverflowError:
        raise VectorError("a component is too large") from None
    if not all(math.isfinite(value) for vector in kept for value in vector):
        raise VectorError("a component is too large")
    return kept


def unit(vectors: list[list[float]]) -> list[list[float]]:
    """Divide every vector by its length; one of length zero stays as it is."""
    result = []
    for vector in vectors:
        total = 0.0
        for value in vector:
            total += value * value
        norm = math.sqrt(total)
        if math.isinf(norm):
            raise VectorError("the length of a vector is not finite")
        result.append([value / norm for value in vector] if norm else vector)
    return result


def vectors_to_text(
    data: bytes | bytearray,
    *,
    dims: int | None = None,
    normalize: bool = False,
    decimals: int = 6,
) -> list[str]:
    """Run the steps one after the other."""
    vectors = cut(parse(data), dims)
    if normalize:
        vectors = unit(vectors)
    return ["[" + ",".join(f"{value:.{decimals}f}" for value in v) + "]" for v in vectors]
