"""The usual way: put a question mark behind every part."""

from __future__ import annotations

import re
from collections.abc import Sequence


def optional_parts_pattern(parts: Sequence[str], flags: int = 0) -> re.Pattern[str]:
    """A pattern in which every part may be missing, also all of them at once."""
    return re.compile("".join(f"(?:{part})?" for part in parts), flags)
