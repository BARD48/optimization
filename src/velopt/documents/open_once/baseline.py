"""The usual way: the retry wraps the whole step, so every attempt opens the document."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypeVar

import pypdfium2 as pdfium
from PIL import Image

from velopt.documents.open_once.optimized import TryAgain

Result = TypeVar("Result")


def render_with_retry(
    source: bytes | str | Path,
    index: int,
    use: Callable[[Image.Image], Result],
    *,
    scales: Sequence[float] = (1.0, 2.0, 3.0),
    open_document: Callable[[bytes | str | Path], pdfium.PdfDocument] = pdfium.PdfDocument,
) -> Result:
    """Open, load, render and close again for each attempt."""
    for attempt, scale in enumerate(scales, start=1):
        with open_document(source) as document:
            page = document[index]
            bitmap = page.render(scale=scale)
            image = bitmap.to_pil()
            bitmap.close()
            page.close()
        try:
            return use(image)
        except TryAgain:
            if attempt == len(scales):
                raise
    raise ValueError("at least one scale is needed")
