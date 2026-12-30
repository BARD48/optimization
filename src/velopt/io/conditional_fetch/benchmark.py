"""Pages visited several times, of which a few change between two rounds.

Two thirds of the pages have a validator (an ETag or a date), the others have none, as on the web.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.servers import Answer, LocalServer, Reply, Request, ask
from velopt.io.conditional_fetch import baseline, optimized

Fetcher = Callable[..., "baseline.PlainFetcher | optimized.ConditionalFetcher"]
ROUNDS = 4


@dataclass(frozen=True)
class Outcome:
    results: list[tuple[bytes, bool]]
    sent: int


class Site:
    """Page contents by number and version; a tenth of the pages changes from round to round."""

    def __init__(self, pages: int, size: int) -> None:
        pick = random.Random(pages)
        self.pages, self.size = pages, size
        self.versions = [[0] * pages]
        for _ in range(ROUNDS - 1):
            changed = set(pick.sample(range(pages), max(1, pages // 10)))
            self.versions.append([v + (n in changed) for n, v in enumerate(self.versions[-1])])
        self.round = 0

    def answer(self, request: Request) -> Reply:
        number = int(request.path[1:])
        version = self.versions[self.round][number]
        body = random.Random(f"{number}-{version}").randbytes(self.size)
        if number % 3 == 2:
            return Reply(body)
        if number % 3 == 1:
            tag = f'"{version}"'
            fresh = request.headers.get("If-None-Match") == tag
            return Reply(b"" if fresh else body, 304 if fresh else 200, {"ETag": tag})
        date = f"Mon, 01 Jan 2024 00:00:{version:02} GMT"
        fresh = request.headers.get("If-Modified-Since") == date
        return Reply(b"" if fresh else body, 304 if fresh else 200, {"Last-Modified": date})


def _start(site: Site) -> tuple[LocalServer, Site]:
    return LocalServer(site.answer).__enter__(), site


def _stop(prepared: tuple[LocalServer, Site]) -> None:
    prepared[0].__exit__(None, None, None)


def _send(url: str, headers: Mapping[str, str]) -> Answer:
    return ask(url, headers=headers)


def _with(make: Fetcher) -> Callable[[tuple[LocalServer, Site]], Outcome]:
    def run(prepared: tuple[LocalServer, Site]) -> Outcome:
        server, site = prepared
        server.reset()
        fetcher = make(_send)
        results = []
        for site.round in range(ROUNDS):
            for number in range(site.pages):
                fetched = fetcher.fetch(server.url(f"/{number}"))
                results.append((fetched.body, fetched.changed))
        return Outcome(results, server.sent)

    return run


SUITE = Suite(
    technique="io.conditional_fetch",
    variants=(
        Variant("always download", _with(baseline.PlainFetcher), setup=_start, teardown=_stop),
        Variant("ask first", _with(optimized.ConditionalFetcher), setup=_start, teardown=_stop),
    ),
    datasets={
        "small": lambda: Site(4, 50_000),
        "medium": lambda: Site(12, 100_000),
        "large": lambda: Site(20, 200_000),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda result: {"sent_by_server": result.sent},
    notes="a local server; over a real network the bytes weigh far more than here",
)
