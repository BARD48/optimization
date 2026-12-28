"""Scopes that close PDF pages and documents in the right order, at a known moment."""

from velopt.documents.close_handles.optimized import (
    HandleClosed,
    OpenDocument,
    OpenPage,
    open_document,
)

__all__ = ["HandleClosed", "OpenDocument", "OpenPage", "open_document"]
