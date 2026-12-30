"""Size a service, its heap, a store's caches, page tables and a vector index."""

from __future__ import annotations

from velopt.memory.sizing import (
    GIB,
    KIB,
    MIB,
    baseline,
    container_budget,
    graph_index_bytes,
    heap_target,
    page_table_bytes,
    pages_for_shared_buffer,
    split_cache,
)


def main() -> None:
    one = baseline.container_budget(300 * MIB, 150 * MIB, 8)
    peak = container_budget(300 * MIB, 150 * MIB, 8, headroom=0.2)
    print(f"service: {one / MIB:,.0f} MiB with one worker, limit for eight {peak / MIB:,.0f} MiB")

    soft = heap_target(1200 * MIB, 2 * GIB, headroom=0.1)
    print(f"heap with 1,200 MiB alive under 2 GiB: soft limit {soft / MIB:,.0f} MiB")
    split = split_cache(16 * GIB, private_bytes=4 * GIB, hot_bytes=5 * GIB)
    print(f"store with 16 GiB: buffer {split.buffer_bytes / GIB:.0f} GiB, ", end="")
    print(f"page cache {split.page_cache_bytes / GIB:.0f} GiB")

    for name, page in (("4 KiB", 4 * KIB), ("2 MiB", 2 * MIB)):
        pages = pages_for_shared_buffer(8 * GIB, page)
        tables = page_table_bytes(8 * GIB, 200, page_bytes=page)
        print(f"8 GiB shared by 200 processes, pages of {name}: {pages:>9,} pages, ", end="")
        print(f"tables up to {tables / MIB:,.1f} MiB")

    for bits, component in ((32, 4), (16, 2)):
        size = graph_index_bytes(1_000_000, 1024, 16, component_bytes=component)
        print(f"graph over a million vectors of 1024 x {bits} bit: {size / GIB:.2f} GiB")

    for wrong in (
        lambda: container_budget(0.5, 150 * MIB, 8),  # type: ignore[arg-type]
        lambda: heap_target(2000 * MIB, 2 * GIB),
    ):
        try:
            wrong()
        except ValueError as error:
            print("refused:", error)


if __name__ == "__main__":
    main()
