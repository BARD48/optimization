"""The usual way: get the page, then look whether it is a new one."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping

from velopt.io.conditional_fetch.optimized import Fetched, FetchError, HttpAnswer


class PlainFetcher:
    """Downloads every time and compares digests. The digests grow with the addresses."""

    def __init__(self, send: Callable[[str, Mapping[str, str]], HttpAnswer]) -> None:
        self._send = send
        self._digests: dict[str, str] = {}

    def fetch(self, url: str) -> Fetched:
        answer = self._send(url, {})
        if answer.status != 200:
            raise FetchError(url, answer.status)
        digest = hashlib.sha256(answer.body).hexdigest()
        changed = self._digests.get(url) != digest
        self._digests[url] = digest
        return Fetched(answer.body, changed, len(answer.body))
