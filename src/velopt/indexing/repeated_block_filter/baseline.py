"""The usual way: every line of every page goes on to the next step."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.indexing.repeated_block_filter.optimized import FilteredPages


def keep_everything(pages: Sequence[str]) -> FilteredPages:
    """The same type of result, with nothing left out."""
    return FilteredPages(tuple(pages), ((),) * len(pages), ())
