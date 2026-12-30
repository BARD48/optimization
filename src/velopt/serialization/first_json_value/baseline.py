"""The usual way: try every slice that begins with a bracket and ends with one."""

from __future__ import annotations

import json
import re
from typing import Any

from velopt.serialization.first_json_value.optimized import JsonSearchError


def first_json_value(text: str) -> Any:
    """Return the first slice that decodes. A truncated value gives way to a piece of it."""
    ends = [found.end() for found in re.finditer(r"[}\]]", text)]
    for opening in re.finditer(r"[{\[]", text):
        start = opening.start()
        for end in ends:
            if end <= start:
                continue
            try:
                return json.loads(text[start:end])
            except ValueError:
                continue
    raise JsonSearchError("the text holds no JSON object or array")
