"""Send vectors as packed binary numbers instead of decimal text.

A payload is a header of 16 bytes and the components of all vectors, one after the other:

====== ==== ==========================================================
offset size content
====== ==== ==========================================================
0      4    ``b"VPAK"``
4      1    version, 1
5      1    type of the components: ``b"e"``, ``b"f"`` or ``b"d"``
6      2    zero
8      4    number of vectors, unsigned
12     4    components of each vector, unsigned
16     ...  the components, IEEE 754, 2, 4 or 8 bytes each
====== ==== ==========================================================

All numbers are little-endian, whatever the machine is.
"""

from __future__ import annotations

import base64
import math
import struct
from collections.abc import Sequence

_HEADER = struct.Struct("<4sBcHII")
_MAGIC, _VERSION = b"VPAK", 1
#: Name of a type -> its letter in ``struct``.
KINDS = {"f2": "e", "f4": "f", "f8": "d"}
_LARGEST = 2**32 - 1


def pack_vectors(
    vectors: Sequence[Sequence[float]], *, kind: str = "f4", as_text: bool = False
) -> bytes:
    """Return a payload with all vectors, which must have the same number of components.

    ``kind`` says how a component is stored:

    - ``"f8"``: 8 bytes, exactly the float.
    - ``"f4"``: 4 bytes, the nearest single precision number: about 7 significant digits.
    - ``"f2"``: 2 bytes, the nearest half precision number: about 3 significant digits, at most
      65504 in size.

    Ties are rounded to even, and values too small for the type become zero or lose digits. With
    ``as_text``, the payload is encoded as Base64 (ASCII bytes), to go inside JSON for example.

    Raises ``ValueError`` for an unknown ``kind``, vectors that are empty or of different lengths,
    NaN, infinities, and components that are not numbers or too large for the type. Pure and safe
    in threads.
    """
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}, not {kind!r}")
    letter, dims = KINDS[kind], len(vectors[0]) if vectors else 0
    if vectors and not dims:
        raise ValueError("a vector without components")
    if len(vectors) > _LARGEST or dims > _LARGEST:
        raise ValueError("too many vectors or components")
    one = struct.Struct(f"<{dims}{letter}")
    parts = [_HEADER.pack(_MAGIC, _VERSION, letter.encode(), 0, len(vectors), dims)]
    for position, vector in enumerate(vectors):
        if len(vector) != dims:
            raise ValueError(f"vector {position}: {len(vector)} components, expected {dims}")
        try:
            parts.append(one.pack(*vector))
            finite = all(map(math.isfinite, vector))
        except (OverflowError, struct.error):
            raise ValueError(f"vector {position}: a component does not fit into {kind}") from None
        if not finite:
            raise ValueError(f"vector {position}: a component is NaN or infinite")
    payload = b"".join(parts)
    return base64.b64encode(payload) if as_text else payload


def unpack_vectors(
    payload: bytes | bytearray | memoryview,
    *,
    as_text: bool = False,
    count: int | None = None,
    dims: int | None = None,
) -> list[list[float]]:
    """Return the vectors of a payload as lists of floats.

    Reading a component back is exact: each stored number is a Python float. ``count`` and ``dims``
    are the numbers the caller expects. ``as_text`` must be as in :func:`pack_vectors`.

    Raises ``ValueError`` unless the payload is exactly one of this format: a wrong mark, version or
    type, a length that does not agree with the header (truncated or followed by more), text that is
    not Base64, a stored NaN or infinity, or another count or dimension than expected. The header is
    checked against the length before any vector is built, so a false count cannot take memory.
    Pure and safe in threads.
    """
    data = base64.b64decode(payload, validate=True) if as_text else bytes(payload)
    if len(data) < _HEADER.size:
        raise ValueError(f"{len(data)} bytes are too few for a header")
    magic, version, code, zero, vectors, components = _HEADER.unpack_from(data)
    if magic != _MAGIC or version != _VERSION or zero:
        raise ValueError("not a payload of vectors, or of another version")
    letter = code.decode("latin-1")
    if letter not in KINDS.values() or bool(vectors) != bool(components):
        raise ValueError("the header is damaged")
    size = _HEADER.size + vectors * components * struct.calcsize(f"<{letter}")
    if len(data) != size:
        raise ValueError(f"expected {size} bytes for {vectors} x {components}, got {len(data)}")
    if count is not None and vectors != count:
        raise ValueError(f"expected {count} vectors, got {vectors}")
    if dims is not None and vectors and components != dims:
        raise ValueError(f"expected {dims} components, got {components}")
    if not vectors:
        return []
    rows = struct.iter_unpack(f"<{components}{letter}", memoryview(data)[_HEADER.size :])
    result = list(map(list, rows))
    for position, row in enumerate(result):
        if not all(map(math.isfinite, row)):
            raise ValueError(f"vector {position}: a component is NaN or infinite")
    return result
