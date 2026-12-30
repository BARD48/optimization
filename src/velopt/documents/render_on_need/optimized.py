"""Look at a page's text layer first, and render the page only if that is not enough.

Recognition works on images, so pipelines render every page to be safe. Many pages carry their text
with them, and reading it is far cheaper than drawing the page. A small check decides, and in doubt
it decides for the image: an unnecessary image costs time, a missing one costs the content.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image


@dataclass(frozen=True)
class ImageDecision:
    """Whether a page has to be rendered, and why."""

    render: bool
    reason: str


@dataclass(frozen=True)
class PageRead:
    """One page: its text layer (``None`` if it could not be read) and an image if needed."""

    index: int
    text: str | None
    decision: ImageDecision
    image: Image.Image | None


def needs_image(
    text: str | None, *, min_characters: int = 50, min_readable: float = 0.95
) -> ImageDecision:
    """Judge a text layer by two counts; everything short of both limits asks for an image.

    ``min_characters`` letters or digits must be there: a page number, a stamp or a row of dots is
    not a text layer. Of all signs but spaces, the share ``min_readable`` must be readable: control
    signs, unassigned and private codes and the replacement sign show a font without a proper
    mapping. Whether the text is *right* cannot be seen from here.
    """
    if min_characters < 1 or not 0 <= min_readable <= 1:
        raise ValueError("min_characters must be at least 1 and min_readable between 0 and 1")
    if text is None:
        return ImageDecision(True, "text could not be read")
    if not text or text.isspace():
        return ImageDecision(True, "no text")
    if sum(map(str.isalnum, text)) < min_characters:
        return ImageDecision(True, "too little text")
    signs = "".join(text.split())
    readable = sum(map(str.isprintable, signs)) - signs.count("\ufffd")
    if readable < min_readable * len(signs):
        return ImageDecision(True, "unreadable signs")
    return ImageDecision(False, "enough text")


def read_pages(
    source: bytes | str | Path,
    *,
    scale: float = 2.0,
    min_characters: int = 50,
    min_readable: float = 0.95,
) -> Iterator[PageRead]:
    """Yield every page of a PDF with its text, and with an RGB image where the text falls short.

    ``scale=1`` is 72 pixels per inch. A page whose text cannot be read is rendered; an error while
    rendering is raised. The document stays open while the iteration runs and is closed when it
    ends in any way, also by ``close()``. PDFium allows one thread at a time in the whole process.
    """
    with pdfium.PdfDocument(source) as document:
        for index in range(len(document)):
            page = document[index]
            try:
                text = _text(page)
                decision = needs_image(
                    text, min_characters=min_characters, min_readable=min_readable
                )
                image = _image(page, scale) if decision.render else None
            finally:
                page.close()
            yield PageRead(index, text, decision, image)


def _text(page: pdfium.PdfPage) -> str | None:
    try:
        textpage = page.get_textpage()
        try:
            return textpage.get_text_range()
        finally:
            textpage.close()
    except pdfium.PdfiumError:
        return None


def _image(page: pdfium.PdfPage, scale: float) -> Image.Image:
    bitmap = page.render(scale=scale)
    try:
        return bitmap.to_pil()
    finally:
        bitmap.close()
