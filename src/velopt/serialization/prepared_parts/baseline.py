"""The usual way: every member is an ordinary string, and the serializer handles all of it."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from velopt.serialization.prepared_parts.optimized import Prepared


def join_document(
    document: Any, *, default: Callable[[Any], Any] | None = None, **options: Any
) -> bytes:
    """``json.dumps(...).encode()``, with the large members decoded to ``str`` first."""

    def as_text(value: Any) -> Any:
        if isinstance(value, Prepared):
            return value.data.decode("ascii")
        if default is None:
            raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")
        return default(value)

    return json.dumps(document, default=as_text, **options).encode()
