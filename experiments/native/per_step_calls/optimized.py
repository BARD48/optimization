"""Three compiled steps with Python lists of floats in between.

Each step by itself is quick, and each can be used alone. But between two steps every number
becomes a Python object, and the next step has to turn it back.
"""

from __future__ import annotations

import json
import math
from typing import Any

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]


class VectorError(ValueError):
    """The answer does not hold exactly the vectors the contract asks for."""


def vectors_to_text_by_steps(
    data: bytes, *, normalize: bool = False, decimals: int = 6
) -> list[str]:
    """Return the text ``"[v,v,...]"`` of every vector of a JSON answer, in index order.

    Contract and result are those of ``velopt.native.vectors_to_text`` without ``dims``: numbers are
    read as the nearest doubles, each vector is divided by its length if asked for (one of length
    zero stays as it is), and components are written with fixed decimals, exact halves to the even
    digit.

    Raises :class:`VectorError` for any irregularity in the answer, and a plain ``ValueError`` for
    ``decimals`` that is not an ``int`` from 1 to 12. If any step declines, Python starts again from
    ``data``. Thread-safe; each step works without the interpreter lock, the conversions between
    the steps need it.
    """
    if type(decimals) is not int or not 1 <= decimals <= 12:
        raise ValueError(f"decimals must be an int from 1 to 12, not {decimals!r}")
    texts = None if _native is None else _compiled_steps(bytes(data), normalize, decimals)
    return _python_steps(data, normalize, decimals) if texts is None else texts


def _compiled_steps(data: bytes, normalize: bool, decimals: int) -> list[str] | None:
    vectors = _native.parse_vectors(data)
    if vectors is not None and normalize:
        vectors = _native.normalize_vectors(vectors)
    return None if vectors is None else _native.format_vectors(vectors, decimals)


def _no_constant(name: str) -> None:
    raise VectorError(f"{name} is not a number a vector can hold")


def _python_steps(data: bytes, normalize: bool, decimals: int) -> list[str]:
    vectors = _parse(data)
    if normalize:
        vectors = [_unit(vector) for vector in vectors]
    return ["[" + ",".join([f"{value:.{decimals}f}" for value in v]) + "]" for v in vectors]


def _parse(data: bytes) -> list[list[float]]:
    try:
        document = json.loads(str(data, "utf-8"), parse_constant=_no_constant)
    except VectorError:
        raise
    except (ValueError, RecursionError) as error:
        raise VectorError(f"the answer is not valid JSON: {error}") from None
    items = document.get("items") if isinstance(document, dict) else None
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise VectorError("the answer has no list of items")
    vectors: list[Any] = [None] * len(items)
    for item in items:
        index, vector = item.get("index"), item.get("vector")
        if type(index) is not int or not 0 <= index < len(items) or vectors[index] is not None:
            raise VectorError(f"index {index!r} is wrong or repeated")
        if type(vector) is not list or not vector or len(vector) != len(items[0]["vector"]):
            raise VectorError(f"vector {index} is empty or of another length")
        if not {int, float}.issuperset(map(type, vector)):
            raise VectorError(f"vector {index} holds something other than numbers")
        try:
            vectors[index] = list(map(float, vector))
        except OverflowError:
            raise VectorError(f"vector {index} holds a number that is too large") from None
        if not all(map(math.isfinite, vectors[index])):
            raise VectorError(f"vector {index} holds a number that is too large")
    return vectors


def _unit(vector: list[float]) -> list[float]:
    total = 0.0
    for value in vector:
        total += value * value
    norm = math.sqrt(total)
    if norm == math.inf:
        raise VectorError("the length of a vector is too large")
    return [value / norm for value in vector] if norm else vector
