"""Keep the first components of a vector and give the result length one again."""

from __future__ import annotations

import math
import sys
from collections.abc import Sequence


def truncate(vector: Sequence[float], dims: int | None, *, renormalize: bool = True) -> list[float]:
    """Return the first ``dims`` components as a new list with Euclidean length one.

    Nothing is cut unless it is asked for: with ``dims=None``, the components are returned as they
    are, whatever ``renormalize`` says. With ``renormalize=False``, the cut components are not
    scaled; their length is then smaller than that of the whole vector.

    **Only for vectors of models that were trained for it** (often called Matryoshka or nested
    representations), whose first components carry the most meaning. For others, a prefix is an
    arbitrary part of the vector, and similarities computed with it are misleading. Compare only
    vectors that were cut to the same number of components.

    Raises ``ValueError`` if ``dims`` is not an ``int`` of at least 1, is larger than the vector, or
    if the kept components have no direction (all zero) or are not finite. Pure and safe in
    threads; ``vector`` is not changed.
    """
    if dims is None:
        return [float(value) for value in vector]
    if type(dims) is not int or dims < 1:
        raise ValueError(f"dims must be None or an int of at least 1, not {dims!r}")
    if dims > len(vector):
        raise ValueError(f"cannot keep {dims} of {len(vector)} components")
    try:
        kept = [float(value) for value in vector[:dims]]
    except OverflowError:
        raise ValueError("a component is too large for a float") from None
    if not all(map(math.isfinite, kept)):
        raise ValueError("a component is NaN or infinite")
    if not renormalize:
        return kept
    norm = math.hypot(*kept)
    if norm == 0:
        raise ValueError(f"the first {dims} components are all zero")
    if not sys.float_info.min <= norm < math.inf:  # extreme: shift all exponents first
        shift = -math.frexp(max(map(abs, kept)))[1]
        kept = [math.ldexp(value, shift) for value in kept]
        norm = math.hypot(*kept)
    return [value / norm for value in kept]
