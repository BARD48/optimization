# Sizing

`memory.sizing`

## Problem

Memory limits are often a round number somebody chose, or the size of one measured request plus a
little. The first busy hour, the two hundredth connection or the index build then shows that a
factor was forgotten.

## When to use it

- Setting a container limit, the number of workers, a heap's soft limit, the split between two
  caches, large pages, or the memory for an index build.
- Reviewing such a number: the formula shows which assumption is wrong.

## Approach

Write the calculation down as a small function whose arguments are the assumptions. Refuse input
that cannot be meant.

## Baseline implementation

[baseline.py](baseline.py) adds the base and one worker, which is what a measurement on a quiet
machine shows.

## Optimized implementation

[optimized.py](optimized.py). All sizes are whole bytes.

| Function | Formula |
|---|---|
| `container_budget(fixed, worker, peak_workers, headroom=0.2)` | `(fixed + worker × peak workers) × (1 + headroom)` |
| `heap_target(live_peak, hard_limit, headroom=0.1)` | `hard limit × (1 − headroom)`, refused unless it is above the live set |
| `split_cache(limit, private, hot)` | buffer = `min(hot, limit − private)`, page cache = the rest |
| `pages_for_shared_buffer(buffer, page_bytes)` | `buffer / page`, rounded up |
| `page_table_bytes(buffer, connections, page_bytes=...)` | `pages × 8 × connections` |
| `graph_index_bytes(rows, dimensions, links)` | `rows × (dimensions × 4 + (2 × links + links / (links − 1)) × 8 + 64)` |

`heap_target` is for runtimes with a soft memory limit. A limit below what is alive can never be
reached, and the collector runs without pause, so such a combination is an error.

`split_cache` is for a store whose own buffer and the system's page cache live under one limit. The
hottest structures go into the buffer, and the page cache gets what is left.

`pages_for_shared_buffer` and `page_table_bytes` belong together. A buffer shared by many processes exists once, but each
process has its own page table entry for every page of it that it touched. Larger pages need fewer
entries.

`graph_index_bytes` is for layered neighbour graphs (HNSW). Its 4, 8 and 64 bytes are arguments.

## Usage

```python
from velopt.memory import GIB, MIB, container_budget, heap_target, page_table_bytes, split_cache

limit = container_budget(400 * MIB, 120 * MIB, peak_workers=6, headroom=0.25)
print(f"limit: {limit / MIB:.0f} MiB")
print(heap_target(live_peak_bytes=700 * MIB, hard_limit_bytes=GIB) // MIB, "MiB soft limit")
print(split_cache(8 * GIB, private_bytes=2 * GIB, hot_bytes=3 * GIB))

for page in (4096, 2 * MIB):
    print(page, page_table_bytes(16 * GIB, connections=300, page_bytes=page) / MIB, "MiB")
```

Run the example with `velopt demo memory.sizing`.

## Benchmark

```bash
velopt bench memory.sizing --quick
```

Limits are calculated for made-up services, whose workers then all run at once.
`over_their_limit` counts the services that would exceed their limit. Both calculations must agree
where there is only one worker. Time does not matter here.

## Time complexity

O(1).

## Space complexity

O(1).

## Trade-offs

- A formula is no measurement. Take `fixed` and `worker` from a real run at its peak, and compare
  the limit with real use afterwards.
- A generous limit is paid for with unused memory, a tight one with killed processes. `headroom`
  makes that choice visible.
- If the peak is far above the average, bounding the concurrency is better than raising the limit.

## Limitations

- `peak_workers` must be enforced by something, such as a semaphore or a pool of fixed size.
  Otherwise the result means nothing.
- `page_table_bytes` is the upper bound, reached when every process has touched the whole buffer.
- `headroom` means a share added on top in `container_budget`, and a share of the hard limit kept free
  in `heap_target`.
- `split_cache` returns zeros where nothing is left. Private memory above the limit is an error.
- `graph_index_bytes` is an estimate for one common design. Implementations differ in the size of a
  link and in what they add to each row.
- Fractions, booleans, negative numbers, a page size that is no power of two and fewer than two
  links raise `ValueError`.
- Pure functions, safe everywhere.

## Tests

`tests/memory/sizing` checks known values by hand, that a larger input never gives a smaller result,
the relation between the functions, and every kind of refused input.
