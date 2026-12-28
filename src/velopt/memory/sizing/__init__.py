"""Small calculators for memory limits that are otherwise chosen by feel."""

from velopt.memory.sizing.optimized import (
    GIB,
    KIB,
    MIB,
    CacheSplit,
    container_budget,
    graph_index_bytes,
    heap_target,
    page_table_bytes,
    pages_for_shared_buffer,
    split_cache,
)

__all__ = [
    "GIB",
    "KIB",
    "MIB",
    "CacheSplit",
    "container_budget",
    "graph_index_bytes",
    "heap_target",
    "page_table_bytes",
    "pages_for_shared_buffer",
    "split_cache",
]
