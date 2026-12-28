"""Leave out the lines that stand on most pages of a source: headers, footers and menus."""

from velopt.indexing.repeated_block_filter.optimized import FilteredPages, page_furniture

__all__ = ["FilteredPages", "page_furniture"]
