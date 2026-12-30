"""Compress every page of a document: all pages first, or through a window."""

from __future__ import annotations

import weakref
import zlib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import accumulate

import pypdfium2 as pdfium

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.page_window import baseline, optimized


@dataclass(frozen=True)
class Outcome:
    """What the consumer made of the pages, and how many rendered pages were alive at once."""

    results: list[tuple[int, int, int, int]]
    peak_images: int


def tracked(image: optimized.PageImage, lives: list[int]) -> optimized.PageImage:
    """Note the birth of the image now, and its death when its memory is really freed."""
    lives.append(1)
    weakref.finalize(image.pixels.obj, lives.append, -1)
    return image


def consume(images: Iterable[optimized.PageImage]) -> list[tuple[int, int, int, int]]:
    """Stands for encoding or uploading a page."""
    return [
        (image.index, image.width, image.height, zlib.crc32(zlib.compress(image.pixels, 1)))
        for image in images
    ]


def _all(data: bytes) -> Outcome:
    lives: list[int] = []

    def drained(images: list[optimized.PageImage]) -> Iterator[optimized.PageImage]:
        while images:
            yield images.pop(0)

    images = [tracked(image, lives) for image in baseline.render_all(data)]
    return Outcome(consume(drained(images)), max(accumulate(lives)))


def _window(window: int) -> Callable[[bytes], Outcome]:
    def run(data: bytes) -> Outcome:
        lives: list[int] = []

        def render(page: pdfium.PdfPage, index: int, scale: float) -> optimized.PageImage:
            return tracked(optimized.render_page(page, index, scale), lives)

        results = consume(optimized.iter_pages(data, window=window, render=render))
        return Outcome(results, max(accumulate(lives)))

    return run


def _document(count: int, width: int = 595, height: int = 842) -> bytes:
    kinds = ("text", "scan", "mixed")
    size = (width // 2, height // 2)
    return make_pdf(
        [Page(kinds[n % 3], width=width, height=height, pixels=size) for n in range(count)]
    )


SUITE = Suite(
    technique="documents.page_window",
    variants=(
        Variant("all pages first", _all),
        Variant("window of 1", _window(1)),
        Variant("window of 3", _window(3)),
    ),
    datasets={
        "small": lambda: _document(5, 150, 200),
        "medium": lambda: _document(12),
        "large": lambda: _document(14),
    },
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"peak_images": outcome.peak_images},
    time_is_secondary=True,
    notes="peak_images is counted by the images themselves, when they are made and freed",
)
