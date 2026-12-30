"""The usual way: a page that may hold more than its text goes to the reader whole."""

from __future__ import annotations

import pypdfium2 as pdfium

from velopt.documents.unexplained_ink.optimized import PageInk, Region


def whole_page(page: pdfium.PdfPage) -> PageInk:
    """One region that is the whole page, whatever it shows."""
    width, height = page.get_size()
    region = Region(page.get_bbox(), (0.0, 0.0, width, height))
    return PageInk((region,), (), 0, 0, 0)
