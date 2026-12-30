"""The usual way: decode the whole document and look the member up."""

from __future__ import annotations

import json
from typing import Any

from velopt.serialization.extract_field.optimized import MISSING, FieldError


def extract_field(data: bytes | bytearray | str, name: str, default: Any = MISSING) -> Any:
    """Return ``json.loads(...)[name]``, with the same errors as the optimized version."""
    document = json.loads(data if isinstance(data, str) else str(data, "utf-8"))
    if not isinstance(document, dict):
        raise FieldError(f"the document is {type(document).__name__}, not an object")
    if name in document:
        return document[name]
    if default is MISSING:
        raise FieldError(f"the document has no member {name!r}")
    return default
