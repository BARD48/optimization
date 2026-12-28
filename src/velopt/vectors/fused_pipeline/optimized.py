"""From the bytes of a JSON answer to the text of each vector, in one pass over the vectors.

Parsing, ordering, cutting, normalising and formatting are usually five steps, and each of them
leaves a list of lists behind. Here, one vector goes all the way before the next one starts, its
text is put straight at its place, and digits that are cut off are never converted.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from typing import Any


class VectorError(ValueError):
    """The answer does not hold exactly the vectors the contract asks for."""


def _no_constant(name: str) -> None:
    raise VectorError(f"{name} is not a number a vector can hold")


_ALL = json.JSONDecoder(parse_constant=_no_constant)
# A number with a fraction or an exponent stays text, as bytes: JSON strings are never bytes.
_AS_TEXT = json.JSONDecoder(parse_constant=_no_constant, parse_float=str.encode)


@lru_cache(maxsize=32)
def _template(components: int, decimals: int) -> str:
    return "[" + ",".join([f"%.{decimals}f"] * components) + "]"


def _items(data: bytes | bytearray, decoder: json.JSONDecoder) -> list[Any]:
    try:
        document = decoder.decode(str(data, "utf-8"))
    except VectorError:
        raise
    except (ValueError, RecursionError) as error:
        raise VectorError(f"the answer is not valid JSON: {error}") from None
    items = document.get("items") if isinstance(document, dict) else None
    if not isinstance(items, list):
        raise VectorError("the answer is not an object with a list called 'items'")
    return items


def _normalised(vector: list[float], position: int) -> list[float]:
    total = 0.0
    for value in vector:  # not sum(): since Python 3.12 it corrects its rounding errors
        total += value * value
    norm = math.sqrt(total)
    if norm == math.inf:
        raise VectorError(f"items[{position}]: the length of the vector is not finite")
    return [value / norm for value in vector] if norm else vector


def vectors_to_text(
    data: bytes | bytearray,
    *,
    dims: int | None = None,
    normalize: bool = False,
    decimals: int = 6,
) -> list[str]:
    """Return the text ``"[v,v,...]"`` of every vector of a JSON answer, in index order.

    Input: ``data`` is strict UTF-8 without a byte order mark and holds a JSON object. Its member
    ``items`` is a list of objects, each with ``index`` and ``vector``, in any order. Other
    members are ignored wherever they stand, but they must be valid JSON. If a name is repeated
    in an object, its last value counts, as in ``json.loads``.

    With ``n`` items, the result has ``n`` strings, and the vector with ``index`` ``i`` is at
    place ``i``. No items give an empty list, whatever the options are. For each vector:

    1. **Read.** A number with a fraction or an exponent is the nearest IEEE 754 double. An integer
       literal is a Python ``int`` converted to the nearest double; so ``-0`` is ``0.0``, while
       ``-0.0`` is ``-0.0``. Ties go to the even double in both cases.
    2. **Cut.** With ``dims``, only the first ``dims`` components are kept.
    3. **Normalise.** With ``normalize``, ``total`` starts at ``0.0``, and ``total += v * v`` runs
       over the kept components from left to right, every step rounded to a double: no fused
       multiply-add, no compensation, no reordering. The norm is ``sqrt(total)``, and each
       component becomes ``v / norm`` (a division, not a multiplication by ``1 / norm``). If the
       norm is zero, the vector stays as it is.
    4. **Write.** Each component is ``format(v, f".{decimals}f")``: fixed decimals, rounded half to
       even on the exact binary value, never an exponent. The sign of a negative zero, and of a
       negative number that rounds to zero, is kept: ``-0.000000``. Components are joined with
       ``,`` between ``[`` and ``]``, without spaces.

    Raises :class:`VectorError`, and returns nothing, on any irregularity:

    - bytes that are not UTF-8, a byte order mark, a document ``json.loads`` refuses (this includes
      an integer with more digits than ``sys.get_int_max_str_digits()`` allows, and nesting too
      deep for it), or ``NaN``, ``Infinity`` or ``-Infinity`` anywhere in it;
    - no object at the top, no list ``items``, an item that is not an object;
    - an ``index`` that is missing, not an integer literal (``1.0`` and ``true`` are not one;
      ``-0`` is, and means 0), repeated, or outside ``0 .. n - 1``;
    - a ``vector`` that is missing, not a list, empty, of another length than the others, or with a
      component that is not a number;
    - ``dims`` larger than the vectors;
    - a kept component too large for a finite double, or, with ``normalize``, a ``total`` that is
      not finite. Components cut off by ``dims`` must be numbers, but their size is not looked at.

    The type of the error is part of the contract, its text is not. If there are several faults,
    any of them may be the one reported.

    Wrong options are the caller's fault, not the answer's: a plain ``ValueError`` when ``dims`` is
    not ``None`` or an ``int`` of at least 1, or ``decimals`` is not an ``int`` from 1 to 12.
    ``TypeError`` when ``data`` is a ``str`` or no bytes at all.

    Thread-safe: only the small cache of templates is shared. It does not wait; on an event loop,
    give large answers to a thread.
    """
    if dims is not None and (type(dims) is not int or dims < 1):
        raise ValueError(f"dims must be None or an int of at least 1, not {dims!r}")
    if type(decimals) is not int or not 1 <= decimals <= 12:
        raise ValueError(f"decimals must be an int from 1 to 12, not {decimals!r}")
    items = _items(data, _AS_TEXT if dims else _ALL)
    numbers = {int, bytes if dims else float}
    texts: list[Any] = [None] * len(items)
    width = 0
    for position, item in enumerate(items):
        if type(item) is not dict:
            raise VectorError(f"items[{position}] is not an object")
        index, vector = item.get("index"), item.get("vector")
        if type(index) is not int or not 0 <= index < len(texts) or texts[index] is not None:
            raise VectorError(f"items[{position}]: index {index!r} is wrong or repeated")
        if type(vector) is not list or not vector or not numbers.issuperset(map(type, vector)):
            raise VectorError(f"items[{position}]: vector is not a list of numbers")
        width = width or len(vector)
        if len(vector) != width or width < (dims or 1):
            raise VectorError(f"items[{position}]: {len(vector)} components, expected {width}")
        try:
            kept = list(map(float, vector[:dims]))
        except OverflowError:
            raise VectorError(f"items[{position}]: a component is too large") from None
        if normalize:
            kept = _normalised(kept, position)
        text = _template(len(kept), decimals) % tuple(kept)
        if "n" in text:  # "inf"; digits, signs and points hold no letter
            raise VectorError(f"items[{position}]: a component is too large")
        texts[index] = text
    return texts
