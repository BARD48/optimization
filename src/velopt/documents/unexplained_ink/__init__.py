"""Find the regions of a page that its text layer does not explain."""

from velopt.documents.unexplained_ink.optimized import (
    InkRegions,
    PageInk,
    Region,
    find_regions,
    find_unexplained,
)

__all__ = ["InkRegions", "PageInk", "Region", "find_regions", "find_unexplained"]
