"""The usual way: open what is needed and leave the closing to the garbage collector."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import pypdfium2 as pdfium

Result = TypeVar("Result")


def map_pages(source: bytes, work: Callable[[pdfium.PdfPage], Result]) -> list[Result]:
    """Every page stays open until the list of pages is gone."""
    document = pdfium.PdfDocument(source)
    pages = list(document)
    return [work(page) for page in pages]
