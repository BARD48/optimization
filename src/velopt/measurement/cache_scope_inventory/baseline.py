"""The usual way: search the source for names that sound like a cache."""

from __future__ import annotations

import re
from collections.abc import Mapping

_SUSPECT = re.compile(r"^(\w*(?:cache|Cache|CACHE)\w*)\s*(?::[^=\n]+)?=", re.M)


def grep_caches(sources: Mapping[str, str]) -> list[str]:
    """``module:name`` of every module level name that contains "cache"."""
    return sorted(
        f"{module}:{match[1]}"
        for module, text in sources.items()
        for match in _SUSPECT.finditer(text)
    )
