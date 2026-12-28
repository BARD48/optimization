"""Try a page at one resolution after another without opening the document again.

Recognising a page can fail because it was rendered too small, so the usual answer is to run the
whole step again with a larger scale. That opens the file, reads its tables and loads the page once
more, although only the rendering has to be repeated. Here the attempts share one open page.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypeVar

import pypdfium2 as pdfium
from PIL import Image

Result = TypeVar("Result")


class TryAgain(Exception):
    """Raised by the user of an image: this one was not good enough, render the next."""


def render_with_retry(
    source: bytes | str | Path,
    index: int,
    use: Callable[[Image.Image], Result],
    *,
    scales: Sequence[float] = (1.0, 2.0, 3.0),
    retry_on: tuple[type[Exception], ...] = (TryAgain,),
    open_document: Callable[[bytes | str | Path], pdfium.PdfDocument] = pdfium.PdfDocument,
) -> Result:
    """Render page ``index`` at each of ``scales`` until ``use(image)`` accepts one.

    ``use`` gets an RGB image and returns the result, or raises one of ``retry_on`` to ask for the
    next scale. There are at most ``len(scales)`` attempts, one after another and without a pause;
    the error of the last one is raised. Any other error ends the attempts at once. To repeat an
    attempt unchanged, name the scale twice. ``scale=1`` is 72 pixels per inch.

    The document is opened once, stays open while ``use`` runs, and is closed at the end in every
    case. Raises ``IndexError`` for a page that does not exist. PDFium allows one thread at a time
    in the whole process, so ``use`` must not render in another thread meanwhile.
    """
    if not scales or any(not scale > 0 for scale in scales):
        raise ValueError("at least one scale is needed, and all must be above 0")
    with open_document(source) as document:
        if not 0 <= index < len(document):
            raise IndexError(f"there is no page {index} in a document of {len(document)}")
        page = document[index]
        try:
            for scale in scales[:-1]:
                try:
                    return use(_image(page, scale))
                except retry_on:
                    continue
            return use(_image(page, scales[-1]))
        finally:
            page.close()


def _image(page: pdfium.PdfPage, scale: float) -> Image.Image:
    bitmap = page.render(scale=scale)
    try:
        return bitmap.to_pil()
    finally:
        bitmap.close()
