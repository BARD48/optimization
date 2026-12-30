"""The usual way: copy the request, take out what does not matter, dump the rest and hash it."""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Collection, Mapping


def digest_fields(
    request: Mapping[str, object],
    relevant: Collection[str],
    *,
    ignored: Collection[str] = (),
) -> str:
    """A key made of everything but the ``ignored`` fields; ``relevant`` is not looked at."""
    cleaned = dict(copy.deepcopy(request))  # a copy, so that the caller's request stays whole
    for name in ignored:
        cleaned.pop(name, None)
    return hashlib.sha256(json.dumps(cleaned, sort_keys=True).encode()).hexdigest()
