"""The usual way: whatever is configured goes straight to ``re``."""

from __future__ import annotations

import re


def search(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None
