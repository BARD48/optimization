"""The usual way: ask for the number of characters and fetch them one by one."""

from __future__ import annotations

import pypdfium2 as pdfium
import pypdfium2.raw as raw


def page_text(page: pdfium.PdfPage) -> str:
    """One call into the library per character."""
    textpage = page.get_textpage()
    try:
        return "".join(
            chr(raw.FPDFText_GetUnicode(textpage, index)) for index in range(textpage.count_chars())
        )
    finally:
        textpage.close()
