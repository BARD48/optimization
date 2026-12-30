"""From the bytes of a JSON answer to the text of each vector, in one call of compiled code.

The numbers never become Python objects: they are read, normalised and written while the
interpreter lock is free. Python sees the bytes that go in and the strings that come out. What the
compiled code does not accept, and everything where it is not installed, takes the Python path.
"""

from __future__ import annotations

import json
import math
import sys
from typing import Any

try:
    from velopt import _native
except ImportError:  # the extension is optional
    _native = None  # type: ignore[assignment]


class VectorError(ValueError):
    """The answer does not hold exactly the vectors the contract asks for."""


def _no_constant(name: str) -> None:
    raise VectorError(f"{name} is not a number a vector can hold")


def _items(data: bytes | bytearray) -> list[Any]:
    try:
        document = json.loads(str(data, "utf-8"), parse_constant=_no_constant)
    except VectorError:
        raise
    except (ValueError, RecursionError) as error:
        raise VectorError(f"the answer is not valid JSON: {error}") from None
    items = document.get("items") if isinstance(document, dict) else None
    if not isinstance(items, list):
        raise VectorError("the answer is not an object with a list called 'items'")
    return items


def _kept(vector: list[Any], dims: int | None, normalize: bool) -> list[float]:
    """The first ``dims`` components as finite floats, divided by their length if asked for."""
    kept = [float(value) for value in vector[:dims]]
    total = 0.0
    for value in kept:  # not sum(): since Python 3.12 it corrects its rounding errors
        total += value * value
    # An infinite component makes the total infinite, so the common case needs one check.
    if total == math.inf and (normalize or math.inf in map(abs, kept)):
        raise OverflowError
    norm = math.sqrt(total) if normalize else 0.0
    return [value / norm for value in kept] if norm else kept


def _in_python(
    data: bytes | bytearray, dims: int | None, normalize: bool, decimals: int
) -> list[str]:
    items = _items(data)
    texts: list[Any] = [None] * len(items)
    width, template = 0, ""
    for position, item in enumerate(items):
        if type(item) is not dict:
            raise VectorError(f"items[{position}] is not an object")
        index, vector = item.get("index"), item.get("vector")
        if type(index) is not int or not 0 <= index < len(texts) or texts[index] is not None:
            raise VectorError(f"items[{position}]: index {index!r} is wrong or repeated")
        if type(vector) is not list or not vector or not {int, float}.issuperset(map(type, vector)):
            raise VectorError(f"items[{position}]: vector is not a list of numbers")
        if not width:
            width = len(vector)
            template = "[" + ",".join([f"%.{decimals}f"] * min(width, dims or width)) + "]"
        if len(vector) != width or width < (dims or 1):
            raise VectorError(f"items[{position}]: {len(vector)} components, expected {width}")
        try:
            texts[index] = template % tuple(_kept(vector, dims, normalize))
        except OverflowError:
            raise VectorError(
                f"items[{position}]: a component or the length is too large"
            ) from None
    return texts


def vectors_to_text(
    data: bytes | bytearray,
    *,
    dims: int | None = None,
    normalize: bool = False,
    decimals: int = 6,
) -> list[str]:
    """Return the text ``"[v,v,...]"`` of every vector of a JSON answer, in index order.

    The contract, down to the last bit, is that of ``velopt.vectors.vectors_to_text``, with and
    without the extension. In short: ``data`` is a JSON object in strict UTF-8 whose member
    ``items`` is a list of objects with ``index`` (each of ``0 .. n - 1`` once, in any order) and
    ``vector`` (numbers, all vectors equally long). For each vector:

    1. **Read** every number as the nearest double. The integer ``-0`` is ``0.0``.
    2. **Cut** to the first ``dims`` components, if given.
    3. **Normalise**, if asked for: ``total += v * v`` from left to right in plain doubles, then
       ``v / sqrt(total)``. A vector of length zero stays as it is.
    4. **Write** ``format(v, f".{decimals}f")`` for each component: rounded half to even on the
       exact binary value, the sign of a negative zero kept.

    Raises :class:`VectorError`, and returns nothing, on any irregularity: a damaged document,
    ``NaN`` or ``Infinity`` anywhere in it, a missing, repeated or wrong ``index``, a vector that is
    empty, of another length or shorter than ``dims``, a component that is no number, or a kept
    component or a length too large for a double. The type of the error is part of the contract;
    its text is not. Errors are always made by the Python path.

    Wrong options are a plain ``ValueError``: ``dims`` that is not ``None`` or an ``int`` of at
    least 1, ``decimals`` that is not an ``int`` from 1 to 12.

    Thread-safe. The compiled code works without the interpreter lock, so several threads can turn
    answers into text at the same time. It does not wait; on an event loop, use a thread.
    """
    if dims is not None and (type(dims) is not int or dims < 1):
        raise ValueError(f"dims must be None or an int of at least 1, not {dims!r}")
    if type(decimals) is not int or not 1 <= decimals <= 12:
        raise ValueError(f"decimals must be an int from 1 to 12, not {decimals!r}")
    if _native is not None and isinstance(data, bytes | bytearray):
        most = None if dims is None else min(dims, sys.maxsize)
        texts = _native.vectors_to_text(bytes(data), most, bool(normalize), decimals)
        if texts is not None:
            return texts
    return _in_python(data, dims, normalize, decimals)
