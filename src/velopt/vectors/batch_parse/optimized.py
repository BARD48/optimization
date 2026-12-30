"""Decode many vectors, each given as its own JSON text, with one call and checks in bulk."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from typing import Any, NoReturn


def _no_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not a number a vector can hold")


_DECODER = json.JSONDecoder(parse_constant=_no_constant)


def _checked(value: Any) -> list[float]:
    """The value as a list of finite floats, or ``ValueError``."""
    if type(value) is not list:
        raise ValueError(f"expected a list of numbers, not {type(value).__name__}")
    kinds = set(map(type, value))
    if not kinds <= {float, int}:
        raise ValueError("a component is not a number")
    try:
        if int in kinds:
            value = list(map(float, value))
        if all(map(math.isfinite, value)):
            return value
    except OverflowError:
        pass
    raise ValueError("a component is too large for a float")


def _together(texts: list[str]) -> list[list[float]]:
    """Decode all texts as one array. ``ValueError`` if any of them is wrong in any way.

    Joining is safe because of the last check: no element holds a string or another list, so the
    bracket in front of each text opens an element, and the one at its end closes one. Then every
    text holds one element at least, and equal counts mean that it holds exactly one.
    """
    if not all(text[:1] == "[" and text[-1:] == "]" for text in texts):
        raise ValueError("a text is not a list")
    vectors = [_checked(value) for value in _DECODER.decode(f"[{','.join(texts)}]")]
    if len(vectors) != len(texts):
        raise ValueError("a text holds several lists")
    return vectors


def _one_by_one(texts: list[str]) -> list[list[float]]:
    """The slow way, which can name the text that is wrong."""
    vectors = []
    for position, text in enumerate(texts):
        try:
            vectors.append(_checked(_DECODER.decode(text)))
        except (ValueError, RecursionError) as error:
            raise ValueError(f"vector {position}: {error}") from None
    return vectors


def parse_vector_batch(
    texts: Iterable[str | bytes], *, count: int | None = None, dims: int | None = None
) -> list[list[float]]:
    """Decode one JSON array of numbers from each text and return them as lists of floats.

    The result equals ``[json.loads(text) for text in texts]`` with integers converted to floats.
    Bytes are strict UTF-8. ``count`` is the number of vectors expected, ``dims`` the number of
    components of each; without ``dims``, all must be as long as the first one.

    Raises ``ValueError``, with the position of the vector at fault: a text that is not exactly one
    JSON array, a component that is no number or not finite (``NaN``, ``1e999``), a wrong length.
    Also if the count is wrong. There is no partial result. Thread-safe; it does not wait.
    """
    parts = []
    for position, text in enumerate(texts):
        try:
            parts.append((text if isinstance(text, str) else str(text, "utf-8")).strip(" \t\n\r"))
        except UnicodeDecodeError as error:
            raise ValueError(f"vector {position}: {error}") from None
    if count is not None and len(parts) != count:
        raise ValueError(f"expected {count} vectors, got {len(parts)}")
    try:
        vectors = _together(parts)
    except (ValueError, RecursionError):
        vectors = _one_by_one(parts)
    if vectors:
        width = len(vectors[0]) if dims is None else dims
        if set(map(len, vectors)) != {width}:
            position = next(n for n, vector in enumerate(vectors) if len(vector) != width)
            found = len(vectors[position])
            raise ValueError(f"vector {position}: {found} components, expected {width}")
    return vectors
