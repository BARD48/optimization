"""The usual way: render every page, because some of them need it."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pypdfium2 as pdfium

from velopt.documents.render_on_need.optimized import ImageDecision, PageRead

_ALWAYS = ImageDecision(True, "always")


def read_pages(source: bytes | str | Path, *, scale: float = 2.0) -> Iterator[PageRead]:
    """Text and image of every page."""
    with pdfium.PdfDocument(source) as document:
        for index in range(len(document)):
            page = document[index]
            textpage = page.get_textpage()
            text = textpage.get_text_range()
            textpage.close()
            bitmap = page.render(scale=scale)
            image = bitmap.to_pil()
            bitmap.close()
            page.close()
            yield PageRead(index, text, _ALWAYS, image)
