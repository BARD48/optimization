"""A document of text pages with some scans in between: render all, or only what needs it."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.render_on_need import baseline, optimized

SCALE = 0.5


@dataclass(frozen=True)
class Document:
    """A file, and the pages in it that hold nothing but text."""

    data: bytes
    pure_text: frozenset[int]


@dataclass(frozen=True)
class Outcome:
    pure_text: frozenset[int]
    pages: list[optimized.PageRead]


def _document(count: int) -> Document:
    """Of five pages, three are text, one is a scan and one a scan with only a page number."""
    pattern = ("text", "text", "scan", "text", "stamped")
    pages = []
    for number in range(count):
        kind = pattern[number % len(pattern)]
        if kind == "stamped":
            pages.append(Page("mixed", lines=[f"Page {number + 1}"], pixels=(300, 420)))
        else:
            pages.append(Page(kind, pixels=(300, 420)))
    texts = frozenset(n for n in range(count) if pattern[n % len(pattern)] == "text")
    return Document(make_pdf(pages), texts)


def _with(read: Callable[..., Iterator[optimized.PageRead]]) -> Callable[[Document], Outcome]:
    return lambda document: Outcome(document.pure_text, list(read(document.data, scale=SCALE)))


def nothing_lost(expected: Outcome, result: Outcome) -> bool:
    """Same texts; an image may be missing only where the page is nothing but text."""
    for full, page in zip(expected.pages, result.pages, strict=True):
        if (full.index, full.text) != (page.index, page.text) or full.image is None:
            return False
        if page.image is None:
            if page.index not in expected.pure_text:
                return False
        elif page.image.tobytes() != full.image.tobytes():
            return False
    return True


SUITE = Suite(
    technique="documents.render_on_need",
    variants=(
        Variant("render every page", _with(baseline.read_pages)),
        Variant("render if needed", _with(optimized.read_pages)),
    ),
    datasets={
        "small": lambda: _document(5),
        "medium": lambda: _document(15),
        "large": lambda: _document(50),
    },
    equivalent=nothing_lost,
    observe=lambda outcome: {
        "pages": len(outcome.pages),
        "rendered": sum(page.image is not None for page in outcome.pages),
    },
    notes="three pages of five are text; the gain follows that share in your own documents",
)
