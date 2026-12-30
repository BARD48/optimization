"""The usual way: files with the same kind of name are taken for the same kind of run."""

from __future__ import annotations

import re


def same_series(first: str, second: str) -> bool:
    """``search-10k-2024-05-01.json`` and ``search-10k-2024-05-08.json``: compared at once."""
    return _series(first) == _series(second)


def _series(name: str) -> str:
    """The name without its date and ending."""
    return re.sub(r"-?\d{4}-\d{2}-\d{2}|\.\w+$", "", name)
