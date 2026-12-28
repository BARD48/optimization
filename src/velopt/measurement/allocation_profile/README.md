# Allocation report by line

`measurement.allocation_profile`

## Problem

A process grows, and people guess which code does it. `sys.getsizeof` answers for one object without
what it refers to: a list of a million strings looks as small as its pointers. And nobody sees the
memory that a call needed for a moment and gave back, although that peak decides whether the process
fits.

## When to use it

- You know which call is suspicious and want the lines behind it.
- You need to tell "keeps much" from "needs much for a moment".
- You want a test that fails when a function starts to retain memory.

## Approach

Python can trace every block it allocates. Take a snapshot, run the call, take another one, and read
the difference per source line. Read the peak separately. Put the tracer back as it was.

## Baseline implementation

[baseline.py](baseline.py) runs the call and returns `sys.getsizeof` of its result.

## Optimized implementation

[optimized.py](optimized.py):

1. Turns `tracemalloc` on if it is off, and collects garbage, so that old cycles do not blur the
   reading.
2. Takes a snapshot, resets the peak and runs the call.
3. Reads the peak, collects garbage again, and takes the second snapshot.
4. Compares the snapshots by file and line, without the lines of the tracer itself. What is still
   held is the sum of the differences.
5. Turns the tracer off again if it was off, also when the call raised.

## Usage

```python
from velopt.measurement import allocation_report


def build():
    scratch = [bytes(1_000) for _ in range(500)]  # given back at the end
    return [bytes(100) for _ in range(len(scratch))]


report = allocation_report(build, top=3)
print("retained:", report.retained, "peak:", report.peak)
for site in report.sites:
    print(site.file, site.line, site.size, site.blocks)
```

`report.result` is what the call returned, and `report.by_file()` adds the listed lines up per file.

## Benchmark

```bash
velopt bench measurement.allocation_profile --quick
```

Both variants run a call that keeps a known number of bytes; `error_pct` is the distance of the
answer to it. The time is secondary: tracing makes the call slower, and the benchmark shows it.

## Time complexity

The tracer adds a constant cost to every allocation. A snapshot is O(blocks alive), so a large
process makes both snapshots slow, however small the call is.

## Space complexity

The tracer keeps a record for every block allocated while it is on. The snapshots are O(blocks
alive).

## Trade-offs

- Do not leave it on in a service: it slows every allocation and takes memory. Use it on one call,
  in a test or on a copy of the load.
- For the memory of the whole process, native libraries included, read the operating system's figure
  instead (`measurement.process_memory`).
- Times measured while the tracer runs say nothing about the code.

## Limitations

- Only memory that goes through Python's allocators is seen. A native library that calls `malloc`
  itself stays invisible.
- `sites` lists what is *retained*. The peak is one number; the lines behind it are not known.
- Everything in the process is traced, so other threads that allocate during the call are counted.
  Reports of several threads run one after another.
- If tracing was already on, its settings stay, but its peak is reset.
- `ValueError` for `top` below 1. An exception of the call passes through.
- Not for coroutines: calling one only creates it.

## Tests

`tests/measurement/allocation_profile` checks that a known allocation is found at its line with its
size, that a passing allocation shows in the peak only, that cyclic garbage does not count, that the
tracer is restored after success, failure and nesting, and that reports in several threads do not
disturb one another.
