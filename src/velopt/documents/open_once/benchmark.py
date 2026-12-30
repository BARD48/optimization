"""Pages that are accepted at the third resolution, with the document opened thrice or once."""

from __future__ import annotations

import zlib
from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2 as pdfium
from PIL import Image

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.open_once import baseline, optimized

SCALES = (0.15, 0.3, 0.45)


@dataclass(frozen=True)
class Outcome:
    """Size and checksum of the accepted images, and how often a document was opened."""

    accepted: list[tuple[int, int, int]]
    opens: int


def _document(count: int, pixels: tuple[int, int]) -> bytes:
    """Many pages of text, with a scan first: its picture is decoded for every new opening."""
    return make_pdf([Page("scan", pixels=pixels), *["text"] * (count - 1)])


def _with(render: Callable[..., tuple[int, int, int]]) -> Callable[[bytes], Outcome]:
    def run(data: bytes) -> Outcome:
        opens = 0

        def open_document(source: bytes) -> pdfium.PdfDocument:
            nonlocal opens
            opens += 1
            return pdfium.PdfDocument(source)

        def use(image: Image.Image) -> tuple[int, int, int]:
            if image.width < 250:
                raise optimized.TryAgain("too small to read")
            return image.width, image.height, zlib.crc32(image.tobytes())

        accepted = [
            render(data, index, use, scales=SCALES, open_document=open_document) for index in (0, 1)
        ]
        return Outcome(accepted, opens)

    return run


SUITE = Suite(
    technique="documents.open_once",
    variants=(
        Variant("open per attempt", _with(baseline.render_with_retry)),
        Variant("open once", _with(optimized.render_with_retry)),
    ),
    datasets={
        "small": lambda: _document(2, (150, 220)),
        "medium": lambda: _document(100, (620, 877)),
        "large": lambda: _document(1000, (1240, 1754)),
    },
    equivalent=lambda expected, result: expected.accepted == result.accepted,
    observe=lambda outcome: {"opens": outcome.opens},
    notes="two pages, three attempts each; the renderings themselves are needed in both",
)
