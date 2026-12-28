"""Pages of which some carry their text only as data that a script would put in place.

The cheap extractor cuts the paragraphs out with a search. The full one walks through all tags
with an HTML parser and unpacks the data. Both do their real work here; a browser instead of the
parser would make the difference larger.
"""

from __future__ import annotations

import html
import json
import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.io.cheap_then_full.baseline import FullFetcher
from velopt.io.cheap_then_full.optimized import EscalatingFetcher

_PARAGRAPH = re.compile(r"<p>(.*?)</p>", re.DOTALL)
Pages = dict[str, str]


class _Reader(HTMLParser):
    """Collects paragraphs, and those a script would create from the page's data."""

    def __init__(self) -> None:
        super().__init__()
        self.inside = ""
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.inside = tag

    def handle_endtag(self, tag: str) -> None:
        self.inside = ""

    def handle_data(self, data: str) -> None:
        if self.inside == "p":
            self.parts.append(data)
        elif self.inside == "script":
            self.parts.extend(json.loads(data)["paragraphs"])


@dataclass(frozen=True)
class Outcome:
    texts: list[str]
    full_calls: int


def _pages(count: int) -> Pages:
    """Five pages per site; every fourth site needs its script."""
    pick = random.Random(count)
    pool = [text(40, seed=seed) for seed in range(50)]
    pages = {}
    for number in range(count):
        site = number // 5
        paragraphs = pick.choices(pool, k=20)
        if site % 4 == 3:
            body = f"<script>{json.dumps({'paragraphs': paragraphs})}</script>"
        else:
            body = "".join(f"<div class=row><p>{html.escape(p)}</p></div>" for p in paragraphs)
        pages[f"https://site-{site}.example/{number}"] = f"<html><body>{body}</body></html>"
    return pages


def _with(
    make: Callable[..., FullFetcher[str] | EscalatingFetcher[str]],
) -> Callable[[Pages], Outcome]:
    def run(pages: Pages) -> Outcome:
        calls = 0

        def cheap(url: str) -> str:
            return "\n".join(map(html.unescape, _PARAGRAPH.findall(pages[url])))

        def full(url: str) -> str:
            nonlocal calls
            calls += 1
            reader = _Reader()
            reader.feed(pages[url])
            reader.close()
            return "\n".join(reader.parts)

        fetcher = make(cheap, full, lambda url, content: len(content) > 200)
        return Outcome([fetcher.fetch(url).content for url in pages], calls)

    return run


SUITE = Suite(
    technique="io.cheap_then_full",
    variants=(
        Variant("always full", _with(lambda cheap, full, test: FullFetcher(full, test))),
        Variant("cheap first", _with(EscalatingFetcher)),
    ),
    datasets={
        "small": lambda: _pages(40),
        "medium": lambda: _pages(400),
        "large": lambda: _pages(1_500),
    },
    equivalent=lambda expected, result: expected.texts == result.texts,
    observe=lambda result: {"pages": len(result.texts), "full_calls": result.full_calls},
    notes="both fetchers do real work on pages in memory; no waiting is simulated",
)
