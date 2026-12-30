"""Pages read by a converter that loses its place now and then and repeats itself from there."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from hashlib import blake2b
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.documents.resume_on_remainder.baseline import process_again
from velopt.documents.resume_on_remainder.optimized import ResumedRun, process_with_remainder


class Page(NamedTuple):
    number: int
    text: str


class Work(NamedTuple):
    documents: list[list[Page]]


def make(documents: int, pages: int) -> Work:
    source = text(4_000, seed=pages)
    return Work(
        [
            [Page(n, source[(d * 37 + n * 101) % 9_000 :][:3_000]) for n in range(pages)]
            for d in range(documents)
        ]
    )


class Converter:
    """Goes wrong about once in as many pages as a document has, at any of them."""

    def __init__(self, seed: int, pages: int) -> None:
        self.pick, self.trouble = random.Random(seed), 1.2 / pages

    def __call__(self, region: Sequence[Page]) -> list[str]:
        """All pages take their time, also those behind the place where it went wrong."""
        results: list[str] = []
        lost = False
        for page in region:
            digest = page.text
            for _ in range(20):
                digest = blake2b(digest.encode() * 4, digest_size=16).hexdigest()
            lost = lost or self.pick.random() < self.trouble
            results.append(results[-1] if lost and results else f"page {page.number}: {digest}")
            if lost and len(results) == 1:
                results[0] = "page ?"
        return results


def belongs(page: Page, result: str) -> bool:
    return result.startswith(f"page {page.number}: ")


def _with(run: Callable[..., ResumedRun[str]]) -> Callable[[Work], list[ResumedRun[str]]]:
    def convert(work: Work) -> list[ResumedRun[str]]:
        return [
            run(pages, Converter(number, len(pages)), belongs, max_runs=200)
            for number, pages in enumerate(work.documents)
        ]

    return convert


SUITE = Suite(
    technique="documents.resume_on_remainder",
    variants=(
        Variant("all again", _with(process_again)),
        Variant("the rest only", _with(process_with_remainder)),
    ),
    datasets={
        "small": lambda: make(4, 20),
        "medium": lambda: make(10, 60),
        "large": lambda: make(15, 160),
    },
    equivalent=lambda expected, result: (
        all(one.complete for one in result)
        and [one.done for one in expected] == [one.done for one in result]
    ),
    observe=lambda results: {
        "runs": sum(one.runs for one in results),
        "pages_processed": sum(one.units_sent for one in results),
    },
    notes="a run costs its pages and nothing else; if starting a run costs much, the gain is less",
)
