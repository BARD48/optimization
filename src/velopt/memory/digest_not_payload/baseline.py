"""The usual way: keep every payload, as text, in a set."""

from __future__ import annotations

import json
from typing import Any


class SeenPayloads:
    """A dictionary cannot be in a set, so its sorted JSON text is."""

    def __init__(self) -> None:
        self._seen: set[str] = set()

    def add(self, payload: Any) -> bool:
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        if text in self._seen:
            return False
        self._seen.add(text)
        return True

    def __len__(self) -> int:
        return len(self._seen)
