"""The usual way: fetch every item of every listing and compare, whatever the dates say."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable


class AskAll:
    """Finds the items whose content changed since the last round, by fetching all of them."""

    def __init__(self) -> None:
        self._digests: dict[tuple[str, str], bytes] = {}

    def round(
        self, source: str, items: Iterable[str], fetch: Callable[[str, str], bytes]
    ) -> list[str]:
        """Returns the changed items. An item that is seen for the first time counts as changed."""
        changed = []
        for item in items:
            digest = hashlib.sha256(fetch(source, item)).digest()
            if self._digests.get((source, item)) != digest:
                changed.append(item)
            self._digests[source, item] = digest
        return changed
