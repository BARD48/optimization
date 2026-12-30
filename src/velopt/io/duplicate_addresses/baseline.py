"""The usual way: every address that is written differently is fetched."""

from __future__ import annotations

from collections.abc import Callable, Iterable


def fetch_all(urls: Iterable[str], fetch: Callable[[str], bytes]) -> dict[str, bytes]:
    """The content for every address. Equal strings are fetched once."""
    return {url: fetch(url) for url in dict.fromkeys(urls)}
