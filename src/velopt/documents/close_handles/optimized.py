"""Open a PDF and its pages in ``with`` blocks, and close them at the end of the block.

A page object is small for Python and large outside of it: fonts, decoded images and the parsed
content live in the PDF library's own memory. The garbage collector sees only the small part and
has no reason to hurry. A list, a cached exception or a reference cycle then keeps megabytes.
"""

from __future__ import annotations

from pathlib import Path
from types import TracebackType

import pypdfium2 as pdfium


class HandleClosed(ValueError):
    """A page or document was used after it had been closed."""


class OpenPage:
    """One open page. ``native`` is the library's page object, for everything it can do."""

    def __init__(self, document: OpenDocument, index: int, native: pdfium.PdfPage) -> None:
        self.index = index
        self._document = document
        self._native: pdfium.PdfPage | None = native

    @property
    def native(self) -> pdfium.PdfPage:
        """The page object. Raises :class:`HandleClosed` after the page or document was closed."""
        if self._native is None:
            raise HandleClosed(f"page {self.index} is closed")
        return self._native

    def close(self) -> None:
        """Close the page and what was opened from it. Calling it again does nothing."""
        native, self._native = self._native, None
        if native is not None:
            self._document._pages.remove(self)
            native.close()

    def __enter__(self) -> OpenPage:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()


class OpenDocument:
    """An open PDF that knows its open pages. Made by :func:`open_document`."""

    def __init__(self, native: pdfium.PdfDocument) -> None:
        self._native: pdfium.PdfDocument | None = native
        self._pages: list[OpenPage] = []
        self._count = len(native)

    @property
    def native(self) -> pdfium.PdfDocument:
        """The document object. Raises :class:`HandleClosed` after it was closed."""
        if self._native is None:
            raise HandleClosed("the document is closed")
        return self._native

    @property
    def open_handles(self) -> int:
        """The document itself and its open pages; 0 when all is closed."""
        return len(self._pages) + (self._native is not None)

    def __len__(self) -> int:
        """The number of pages. It stays known after closing."""
        return self._count

    def page(self, index: int) -> OpenPage:
        """Open page ``index``; use the result in a ``with`` block.

        Raises ``IndexError`` for a page that does not exist and ``PdfiumError`` for a damaged one.
        """
        native = self.native
        if not 0 <= index < self._count:
            raise IndexError(f"there is no page {index} in a document of {self._count}")
        page = OpenPage(self, index, native[index])
        self._pages.append(page)
        return page

    def close(self) -> None:
        """Close the pages still open, last opened first, then the document. Repeatable."""
        try:
            while self._pages:
                self._pages[-1].close()
        finally:
            native, self._native = self._native, None
            if native is not None:
                native.close()

    def __enter__(self) -> OpenDocument:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()


def open_document(source: bytes | str | Path, *, password: str | None = None) -> OpenDocument:
    """Open a PDF for use in a ``with`` block.

    Pages are closed before their document, also when an error leaves the block, and a file is free
    to be deleted afterwards. Raises ``PdfiumError`` for data that is no PDF or a wrong password,
    and ``FileNotFoundError`` for a missing file.

    Not safe for several threads: PDFium allows one at a time in the whole process.
    """
    return OpenDocument(pdfium.PdfDocument(source, password))
