"""The usual way: five steps, each with its own pass over all vectors and its own result."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any

from velopt.vectors.fused_pipeline.optimized import VectorError

Vectors = list[list[float]]


def _refuse(name: str) -> None:
    raise VectorError(f"{name} is not a number a vector can hold")


def parse(data: bytes | bytearray) -> list[dict[str, Any]]:
    """Decode the answer and check the shape of every item."""
    try:
        document = json.loads(str(data, "utf-8"), parse_constant=_refuse)
    except VectorError:
        raise
    except (ValueError, RecursionError) as error:
        raise VectorError(f"the answer is not valid JSON: {error}") from None
    if not isinstance(document, dict) or not isinstance(document.get("items"), list):
        raise VectorError("the answer is not an object with a list called 'items'")
    items = document["items"]
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("vector"), list):
            raise VectorError("an item holds no vector")
        if type(item.get("index")) is not int:
            raise VectorError("an item holds no index")
        if not item["vector"] or len(item["vector"]) != len(items[0]["vector"]):
            raise VectorError("the vectors are empty or of different lengths")
        if any(type(value) not in (int, float) for value in item["vector"]):
            raise VectorError("a component is not a number")
    return items


def order(items: list[dict[str, Any]]) -> Vectors:
    """Sort by index, then make sure that no index is missing or repeated."""
    ordered = sorted(items, key=lambda item: item["index"])
    if [item["index"] for item in ordered] != list(range(len(items))):
        raise VectorError("the indexes are not 0, 1, 2, ...")
    return [item["vector"] for item in ordered]


def cut(vectors: Vectors, dims: int | None) -> Vectors:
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


def unit(vectors: Vectors) -> Vectors:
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


def write(vectors: Vectors, decimals: int) -> list[str]:
    """Format one component at a time."""
    return ["[" + ",".join(f"{value:.{decimals}f}" for value in v) + "]" for v in vectors]


def vectors_to_text(
    data: bytes | bytearray,
    *,
    dims: int | None = None,
    normalize: bool = False,
    decimals: int = 6,
    order: Callable[[list[dict[str, Any]]], Vectors] = order,
    write: Callable[[Vectors, int], list[str]] = write,
) -> list[str]:
    """Run the steps one after the other. ``order`` and ``write`` can be exchanged one by one."""
    if dims is not None and (type(dims) is not int or dims < 1):
        raise ValueError(f"dims must be None or an int of at least 1, not {dims!r}")
    if type(decimals) is not int or not 1 <= decimals <= 12:
        raise ValueError(f"decimals must be an int from 1 to 12, not {decimals!r}")
    vectors = cut(order(parse(data)), dims)
    return write(unit(vectors) if normalize else vectors, decimals)
