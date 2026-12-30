"""The usual way: render the document, then work through the list."""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium

from velopt.documents.page_window.optimized import PageImage


def render_all(source: bytes | str | Path, *, scale: float = 1.0) -> list[PageImage]:
    """Every page of the document is in memory before the first one is used."""
    images = []
    with pdfium.PdfDocument(source) as document:
        for index in range(len(document)):
            page = document[index]
            bitmap = page.render(scale=scale, rev_byteorder=True)
            pixels = memoryview(bitmap.buffer).cast("B")
            images.append(PageImage(index, bitmap.width, bitmap.height, bitmap.stride, pixels))
            bitmap.close()
            page.close()
    return images
