"""Render a page only when its text layer is not enough."""

from velopt.documents.render_on_need.optimized import (
    ImageDecision,
    PageRead,
    needs_image,
    read_pages,
)

__all__ = ["ImageDecision", "PageRead", "needs_image", "read_pages"]
