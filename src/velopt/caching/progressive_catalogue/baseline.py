"""The usual way: the whole catalogue goes along with every request."""

from __future__ import annotations

import json
from collections.abc import Iterable

from velopt.caching.progressive_catalogue.optimized import Lookup, Option, Selection


class WholeCatalogue:
    """Encodes the catalogue once and sends all of it each time."""

    def __init__(self, options: Iterable[Option]) -> None:
        self._options = {option.name: option for option in options}
        content = {
            "names": list(self._options),
            "details": {name: option.details for name, option in self._options.items()},
        }
        payload = json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()
        self._whole = Selection(tuple(self._options), True, payload)

    def select(self, request: str, *, looked_up: Iterable[str] = ()) -> Selection:
        return self._whole

    def lookup(self, name: str) -> Lookup:
        return Lookup(name, self._options.get(name))
