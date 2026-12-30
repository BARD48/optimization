"""Read the text layer of a PDF page in one call.

The library offers its characters one by one and as a whole range. Every call crosses from Python
into C and back, so a loop over a page pays that crossing thousands of times for the same text.
"""

from __future__ import annotations

import pypdfium2 as pdfium

#: A hyphen at the end of a line, where the word goes on: the range call writes the first sign, the
#: call per character the second. Neither occurs in real text.
_RANGE_HYPHEN, _HYPHEN = "\ufffe", "\x02"


def page_text(page: pdfium.PdfPage) -> str:
    """Return the text layer of an open page, ``""`` if it has none.

    The order is the one in which the page draws its text, and lines end with ``\\r\\n``, as the
    library reports them. A word divided by a hyphen at a line end comes back in one piece, with
    ``\\x02`` where the hyphen and the line end were. The page stays open; the text handle made here
    is closed, also after an error. Raises ``PdfiumError`` if the text cannot be loaded.

    PDFium allows one thread at a time in the whole process: callers with threads need a lock.
    """
    textpage = page.get_textpage()
    try:
        return textpage.get_text_range().replace(_RANGE_HYPHEN, _HYPHEN)
    finally:
        textpage.close()
