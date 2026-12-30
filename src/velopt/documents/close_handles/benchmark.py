"""Work on every page of a document, with pages left to the collector or closed in scopes."""

from __future__ import annotations

import weakref
import zlib
from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2 as pdfium

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.close_handles import baseline, optimized

Work = Callable[[pdfium.PdfPage], int]


@dataclass(frozen=True)
class Outcome:
    """A checksum per page, and how many of the pages worked on were still open at the most."""

    results: list[int]
    open_pages: int


def in_scopes(data: bytes, work: Work) -> list[int]:
    results = []
    with optimized.open_document(data) as document:
        for index in range(len(document)):
            with document.page(index) as page:
                results.append(work(page.native))
    return results


def _with(run: Callable[[bytes, Work], list[int]]) -> Callable[[bytes], Outcome]:
    def measured(data: bytes) -> Outcome:
        seen: list[weakref.ref[pdfium.PdfPage]] = []
        most = 0

        def work(page: pdfium.PdfPage) -> int:
            nonlocal most
            seen.append(weakref.ref(page))
            still_open = [known for ref in seen if (known := ref()) is not None and known.raw]
            most = max(most, len(still_open))
            bitmap = page.render(scale=0.5)
            checksum = zlib.crc32(bitmap.buffer)
            bitmap.close()
            return checksum

        return Outcome(run(data, work), most)

    return measured


def _document(count: int, pixels: tuple[int, int] = (620, 877)) -> bytes:
    return make_pdf([Page("scan" if n % 2 else "text", pixels=pixels) for n in range(count)])


SUITE = Suite(
    technique="documents.close_handles",
    variants=(
        Variant("left to the collector", _with(baseline.map_pages)),
        Variant("closed in scopes", _with(in_scopes)),
    ),
    datasets={
        "small": lambda: _document(4, (200, 280)),
        "medium": lambda: _document(16),
        "large": lambda: _document(60),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"open_pages": outcome.open_pages},
    time_is_secondary=True,
    notes="native memory is not Python's: use --isolate to see it in the process peak",
)
