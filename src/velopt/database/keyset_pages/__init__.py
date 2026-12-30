"""Pages that continue after the last row seen, instead of counting rows to skip."""

from velopt.database.keyset_pages.optimized import CursorError, Page, fetch_page, iter_keyset

__all__ = ["CursorError", "Page", "fetch_page", "iter_keyset"]
