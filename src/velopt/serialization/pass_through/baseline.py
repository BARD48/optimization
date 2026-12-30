"""The usual way: decode the body, check it, and encode it again whether or not it changed."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any


def forward_body(
    body: bytes,
    changes: Mapping[str, Any] | None = None,
    *,
    check: Callable[[dict[str, Any]], object] | None = None,
) -> bytes:
    """Return a newly written body with the changes applied."""
    document = json.loads(body)
    if not isinstance(document, dict):
        raise ValueError(f"the body is {type(document).__name__}, not an object")
    document.update(changes or {})
    if check is not None:
        check(document)
    return json.dumps(document, separators=(",", ":")).encode()
