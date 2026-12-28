"""Forward a JSON body as it came, and write it again only when something in it must change."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any


def _same(left: Any, right: Any) -> bool:
    """Whether two values have the same JSON text. ``1``, ``1.0`` and ``True`` do not."""
    return bool(left == right) and json.dumps(left) == json.dumps(right)


def _is_plain_utf8(body: bytes) -> bool:
    """Whether every receiver reads the bytes as this function does."""
    if b"\0" in body[:4] or body.startswith(b"\xef\xbb\xbf"):
        return False
    try:
        str(body, "utf-8")
    except UnicodeDecodeError:
        return False
    return True


def forward_body(
    body: bytes,
    changes: Mapping[str, Any] | None = None,
    *,
    check: Callable[[dict[str, Any]], object] | None = None,
) -> bytes:
    """Return the body to send on: ``body`` itself if it can be, a new one if it must be.

    ``changes`` maps top-level members to the JSON values they must have. A member that already has
    its value, with the same type, is no change. ``check`` receives the decoded object **after**
    the changes, so it judges what is sent; it refuses the body by raising, and that error reaches
    the caller. It must not modify the object.

    The original bytes are returned when nothing changes and they can be read in one way only. The
    body is written again, as compact JSON in ASCII, when

    - a member changes or is added (changed members keep their place, new ones come last);
    - a name is repeated in some object: this function sees the last value, but a receiver may take
      the first one, and then the check would have judged something else;
    - it is not strict UTF-8 without a byte order mark.

    A body that is written again equals ``json.dumps({**json.loads(body), **changes},
    separators=(",", ":")).encode()``.

    Raises ``ValueError`` (``json.JSONDecodeError``, ``UnicodeDecodeError``) if the body is not JSON
    or not an object, ``RecursionError`` for very deep nesting, and what ``json.dumps`` raises for a
    changed value that JSON cannot hold. Thread-safe; it does not wait.
    """
    repeated = False

    def collect(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        nonlocal repeated
        members = dict(pairs)
        repeated = repeated or len(members) != len(pairs)
        return members

    document = json.loads(body, object_pairs_hook=collect)
    if not isinstance(document, dict):
        raise ValueError(f"the body is {type(document).__name__}, not an object")
    changed = {
        name: value
        for name, value in (changes or {}).items()
        if name not in document or not _same(document[name], value)
    }
    document.update(changed)
    if check is not None:
        check(document)
    if not changed and not repeated and _is_plain_utf8(body):
        return bytes(body)
    return json.dumps(document, separators=(",", ":")).encode()
