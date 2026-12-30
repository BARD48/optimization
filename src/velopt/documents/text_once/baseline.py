"""The usual way: every check asks the PDF library for the text it needs."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pypdfium2 as pdfium


class DocumentText:
    """The same interface, but each access loads the page and extracts its text again."""

    def __init__(self, source: bytes | str | Path) -> None:
        self._document = pdfium.PdfDocument(source)
        self.extractions = 0

    def __len__(self) -> int:
        return len(self._document)

    def __getitem__(self, index: int) -> str:
        page = self._document[index]
        try:
            textpage = page.get_textpage()
            try:
                self.extractions += 1
                return textpage.get_text_range()
            finally:
                textpage.close()
        finally:
            page.close()

    def __iter__(self) -> Iterator[str]:
        return (self[index] for index in range(len(self)))

    def close(self) -> None:
        self._document.close()
