"""Render a PDF page straight into the channel order that is needed.

PDFium writes blue, green, red unless told otherwise. Converting that to RGB reads and writes every
pixel once more and holds the page twice meanwhile. The renderer has a switch for the byte order;
with it the pixels are RGB from the start, and the buffer can be used as it is.
"""

from __future__ import annotations

from dataclasses import dataclass

import pypdfium2 as pdfium


@dataclass(frozen=True)
class RgbPage:
    """``height`` rows of ``stride`` bytes, three bytes per pixel, red first, top row first."""

    width: int
    height: int
    stride: int
    pixels: memoryview


def render_rgb(page: pdfium.PdfPage, *, dpi: float = 150) -> RgbPage:
    """Render an open page at ``dpi`` pixels per inch, in RGB on white.

    The resolution is always the given one; it is never taken from the page or guessed. The pixels
    are the renderer's own buffer, not a copy; they stay valid after the page is closed. Form
    fields are not drawn unless the document's forms were initialised before.

    Raises ``ValueError`` for a resolution that is not positive. PDFium allows one thread at a time
    in the whole process: callers with threads need a lock.
    """
    if not dpi > 0:
        raise ValueError("dpi must be positive")
    bitmap = page.render(scale=dpi / 72, rev_byteorder=True)
    try:
        pixels = memoryview(bitmap.buffer).cast("B")
        return RgbPage(bitmap.width, bitmap.height, bitmap.stride, pixels)
    finally:
        bitmap.close()
