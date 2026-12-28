"""Pages of a site on a local server, linked with and without tracking parameters."""

from __future__ import annotations

import http.client
import random
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from velopt.bench import Suite, Variant
from velopt.bench.servers import LocalServer, Reply, Request
from velopt.io.duplicate_addresses.baseline import fetch_all
from velopt.io.duplicate_addresses.optimized import PatternWatch, fetch_distinct

Fetch = Callable[[str], bytes]


@dataclass(frozen=True)
class Site:
    server: LocalServer
    urls: list[str]


@dataclass(frozen=True)
class Outcome:
    contents: list[bytes]
    fetches: int


def _answer(request: Request) -> Reply:
    """Items look at ``size``, lists at ``page``; nothing looks at ``ref`` and ``visit``."""
    parts = urlsplit(request.path)
    query = parse_qs(parts.query)
    seen = {name: query.get(name) for name in ("size", "page")}
    return Reply(f"{parts.path} {seen} ".encode() * 200)


def _paths(pages: int) -> list[str]:
    pick = random.Random(pages)
    paths = []
    for number in range(pages):
        front = f"/list/{number}?page=" if number % 10 == 0 else f"/item/{number}?size="
        for path in (front + "1", front + "2"):
            paths.append(path)
            for _ in range(pick.randrange(4)):
                tail = f"&ref={pick.choice(['mail', 'home'])}&visit={pick.randrange(10**9)}"
                paths.append(path + tail)
            if pick.random() < 0.2:
                paths.append(path + "#reviews")
    pick.shuffle(paths)
    return paths


def _start(paths: list[str]) -> Site:
    server = LocalServer(_answer).__enter__()
    return Site(server, [server.url(path) for path in paths])


def _stop(site: Site) -> None:
    site.server.__exit__(None, None, None)


def _with(crawl: Callable[[list[str], Fetch], dict[str, bytes]]) -> Callable[[Site], Outcome]:
    def run(site: Site) -> Outcome:
        fetches = 0
        connection = http.client.HTTPConnection(site.server.host, site.server.port, timeout=10)

        def fetch(url: str) -> bytes:
            nonlocal fetches
            fetches += 1
            parts = urlsplit(url)
            connection.request("GET", f"{parts.path}?{parts.query}")
            return connection.getresponse().read()

        try:
            contents = crawl(site.urls, fetch)
        finally:
            connection.close()
        return Outcome([contents[url] for url in site.urls], fetches)

    return run


def _distinct(urls: list[str], fetch: Fetch) -> dict[str, bytes]:
    return fetch_distinct(urls, fetch, PatternWatch())


SUITE = Suite(
    technique="io.duplicate_addresses",
    variants=(
        Variant("every address", _with(fetch_all), setup=_start, teardown=_stop),
        Variant("one per content", _with(_distinct), setup=_start, teardown=_stop),
    ),
    datasets={
        "small": lambda: _paths(20),
        "medium": lambda: _paths(60),
        "large": lambda: _paths(200),
    },
    equivalent=lambda expected, result: expected.contents == result.contents,
    observe=lambda result: {
        "fetches": result.fetches,
        "different_contents": len(set(result.contents)),
    },
    notes="the server answers at once over the loopback interface; across a network each fetch"
    " saved is worth far more",
)
