# Heap trim

`memory.heap_trim`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

A process does one large piece of work, frees everything, and stays as large as at its peak. The C
library keeps the free space for later, and a few living blocks between the free ones hold whole
regions in place. In a container this looks like a leak.

## When to use it

- A long-lived process on Linux with glibc has rare, high peaks and long quiet times in between.
- You have measured that its resident memory stays high after a peak, and that the next requests
  do not need it.

## Approach

Two ways to compare. Ask glibc to return free pages after the peak (`malloc_trim`), or split the
work into chunks so that there is no peak.

## Baseline implementation

[baseline.py](baseline.py) runs the work and leaves the heap alone.

## Optimized implementation

[optimized.py](optimized.py):

- `trim_heap()` calls `malloc_trim` through `ctypes`. On other systems and C libraries it does
  nothing and returns `False`; `trim_unavailable()` gives the reason.
- `run_and_trim(work)` runs a function and trims after its local data is gone.
- `in_chunks(items, size)` is all that the other way needs.

## Usage

```python
from experiments.memory.heap_trim import in_chunks, run_and_trim, trim_unavailable

print(trim_unavailable() or "trimming works here")
print(run_and_trim(lambda: len([bytes(3000) for _ in range(1000)])))
print(sum(len(chunk) for chunk in in_chunks(range(1000), 100)))
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench memory.heap_trim --quick
```

The same work is done at once, at once with a trim, and in chunks. The results are compared.
`retained_bytes` is the resident memory a fresh process has gained when the work is over. Where
`malloc_trim` does not exist, that variant is reported as skipped.

## Time complexity

Trimming walks the whole heap: O(free blocks). Chunks cost nothing beyond the loop.

## Space complexity

The peak is the same with and without trimming; only what stays afterwards can shrink. With chunks
the peak itself is one chunk.

## Trade-offs

Why it is not recommended:

- It treats the symptom. The peak still happens, and the limit of a container has to allow for it.
  Working in chunks removes the peak on every system and needs no trimming.
- Memory that the process needs again soon is returned and then fetched again, page by page.
- Python's small objects do not live in this heap but in areas of Python's own allocator, which
  trimming does not touch.
- glibc returns large blocks by itself. Trimming only matters for many blocks of middling size.
- Setting `MALLOC_ARENA_MAX`, or using another allocator, often does more for programs with threads.

## Limitations

- Linux with glibc only. Elsewhere the functions are safe and without effect.
- The call blocks, and other threads that allocate wait for it. Do not call it for each request.
- After an error the traceback still refers to the work's variables, so there is less to return.
- How much is returned depends on where the living blocks lie; `trim_heap` promises nothing.

## Tests

`tests/experiments/memory/heap_trim` checks results, order of events, errors, systems without the
function and chunking with a stand-in for the C library, and that a real trim leaves data alone.
