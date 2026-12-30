"""Pages of text, text with a picture and scans: send whole pages, or only what needs reading."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pypdfium2 as pdfium

from velopt.bench import Suite, Variant
from velopt.bench.pdfs import Page, make_pdf
from velopt.documents.crop_region.optimized import render_region
from velopt.documents.unexplained_ink import baseline, optimized

#: The resolution the expensive reader gets.
FINE = 2.0


@dataclass(frozen=True)
class Outcome:
    data: bytes
    #: For every page, the pixel boxes at ``FINE`` that were rendered for the reader.
    pages: list[list[tuple[int, int, int, int]]]


def _document(*kinds: str) -> bytes:
    """``mixed`` holds text above and a picture in the lower half; ``scan`` has no text."""
    return make_pdf([Page(kind, pixels=(300, 420)) for kind in kinds])


def _with(find: Callable[[pdfium.PdfPage], optimized.PageInk]) -> Callable[[bytes], Outcome]:
    def run(data: bytes) -> Outcome:
        pages = []
        with pdfium.PdfDocument(data) as document:
            for page in document:
                size = page.get_size()
                boxes = [region.pixel_box(FINE, size) for region in find(page).regions]
                for box in boxes:
                    render_region(page, box, scale=FINE).packed()
                pages.append(boxes)
                page.close()
        return Outcome(data, pages)

    return run


def nothing_lost(expected: Outcome, result: Outcome) -> bool:
    """Every dark pixel of a picture lies in a region; a page without a picture sends nothing.

    The made pages are upright, and a picture fills the width of the page from its foot upwards.
    """
    with pdfium.PdfDocument(result.data) as document:
        for page, boxes in zip(document, result.pages, strict=True):
            pictures = list(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]))
            bitmap = page.render(scale=FINE, grayscale=True)
            grey = bytearray(bitmap.buffer)
            width, height, stride = bitmap.width, bitmap.height, bitmap.stride
            bitmap.close()
            tops = [height - int(picture.get_bounds()[3] * FINE) for picture in pictures]
            page.close()
            if not tops:
                if boxes:
                    return False
                continue
            for x0, y0, x1, y1 in boxes:
                for y in range(y0, y1):
                    grey[y * stride + x0 : y * stride + x1] = b"\xff" * (x1 - x0)
            # One row is left out where the picture meets the text above it.
            rows = range(max(0, min(tops)) + 1, height)
            if any(min(grey[y * stride : y * stride + width]) < 230 for y in rows):
                return False
    return True


SUITE = Suite(
    technique="documents.unexplained_ink",
    variants=(
        Variant("whole pages", _with(baseline.whole_page)),
        Variant("unexplained regions", _with(optimized.find_unexplained)),
    ),
    datasets={
        "small": lambda: _document("text", "mixed", "scan"),
        "medium": lambda: _document(*("text", "text", "mixed", "text", "scan") * 2),
        "large": lambda: _document(*("text", "text", "mixed", "text", "scan") * 6),
        "scans": lambda: _document(*("scan",) * 5),
    },
    equivalent=nothing_lost,
    observe=lambda outcome: {
        "pages": len(outcome.pages),
        "pixels_sent": sum(
            (x1 - x0) * (y1 - y0) for page in outcome.pages for x0, y0, x1, y1 in page
        ),
    },
    time_is_secondary=True,
    notes="the time is that of checking and rendering only; what the pixels cost at the reader"
    " is not in it. A scan has no text to take away: what is left out there is only empty paper,"
    " in many strips",
)
