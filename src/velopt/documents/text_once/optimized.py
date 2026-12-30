"""The text of a PDF, extracted once per page and shared by everything that reads it.

"Has it text?", "which language?", "does it name a date?": every check needs the text layer, and
each one that extracts it for itself makes the PDF library parse the page again. Here the first
question about a page extracts its text; strings do not change, so all others share it.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from types import TracebackType

import pypdfium2 as pdfium


class DocumentText:
    """The pages of a PDF as strings: ``text[0]``, ``len(text)``, ``for page in text``.

    Pages are read when they are first asked for. When the last page has been read, the document is
    closed by itself; :meth:`close` or a ``with`` block closes it earlier. Text read before stays
    available after that, a page that was never read raises ``ValueError``.

    Any number of threads may share one object: a lock lets one of them extract while the others
    wait, so no page is read twice. PDFium allows one thread at a time in the whole process; pass a
    ``lock`` that your other PDFium code also takes if there is any.
    """

    def __init__(
        self,
        source: bytes | str | Path,
        *,
        password: str | None = None,
        lock: threading.Lock | None = None,
    ) -> None:
        self._lock = lock or threading.Lock()
        #: How many pages were really extracted.
        self.extractions = 0
        with self._lock:
            self._document: pdfium.PdfDocument | None = pdfium.PdfDocument(source, password)
            self._texts: list[str | None] = [None] * len(self._document)

    def __len__(self) -> int:
        return len(self._texts)

    def __getitem__(self, index: int) -> str:
        """The text of page ``index``. Raises ``IndexError`` beyond the last page."""
        text = self._texts[index]
        if text is not None:
            return text
        with self._lock:
            text = self._texts[index]  # another thread may have been faster
            if text is None:
                text = self._texts[index] = self._extract(index % len(self._texts))
                self.extractions += 1
                if self.extractions == len(self._texts):
                    self._close()
        return text

    def __iter__(self) -> Iterator[str]:
        return (self[index] for index in range(len(self)))

    def _extract(self, index: int) -> str:
        if self._document is None:
            raise ValueError(f"the document was closed before page {index} was read")
        page = self._document[index]
        try:
            textpage = page.get_textpage()
            try:
                return textpage.get_text_range()
            finally:
                textpage.close()
        finally:
            page.close()

    def _close(self) -> None:
        if self._document is not None:
            self._document.close()
            self._document = None

    def close(self) -> None:
        """Close the document. Calling it again does nothing."""
        with self._lock:
            self._close()

    def __enter__(self) -> DocumentText:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.close()
