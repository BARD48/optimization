"""Render the pages of a PDF as they are consumed, with a small, fixed read-ahead."""

from velopt.documents.page_window.optimized import (
    PDFIUM_LOCK,
    PageImage,
    iter_pages,
    render_page,
)

__all__ = ["PDFIUM_LOCK", "PageImage", "iter_pages", "render_page"]
