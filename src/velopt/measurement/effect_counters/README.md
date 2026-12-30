# Required work

`measurement.effect_counters`

## Problem

A benchmark became ten times faster over night. The index had failed to load, every search returned
nothing, and the clock was happy. A run that skips its work looks like the best run of all.

## When to use it

- A benchmark or load test goes through layers that may answer without working: caches, filters,
  fallbacks, mock services.
- A run has a cold and a warm variant, and you must know which one you measured.
- A test should fail when a query is sent a hundred times instead of once.

## Approach

Let the code count what it does, in units that mean work: queries, rows, bytes, misses. Let each run
state how much it expects. If the counts do not match, there is no result, only an error.

## Baseline implementation

[baseline.py](baseline.py) takes the time of a run and returns it.

## Optimized implementation

[optimized.py](optimized.py):

1. `WorkCounter` keeps named counts under a lock. Counts only grow.
2. `counting` wraps a function you cannot change: it adds one for each call that returned, or an
   amount read from the result.
3. `require_work` compares the counts before and after a block with exact numbers or ranges, and
   raises `WorkMissing` with every mismatch in one message.
4. A name that was never counted is 0, so a misspelt name fails too.

## Usage

```python
from velopt.measurement import WorkCounter, WorkMissing, require_work

counter = WorkCounter()
load = counter.counting("rows", lambda: ["a", "b", "c"], amount=len)

with require_work(counter, rows=3):
    load()

try:
    with require_work(counter, rows=(1, None), queries=1):
        pass  # everything came from a cache
except WorkMissing as error:
    print("invalid run:", error)
```

## Benchmark

```bash
velopt bench measurement.effect_counters --quick
```

Every fourth run searches an empty index. Both variants must return the same answers for the healthy
runs; `broken_runs_accepted` counts the others that were taken for results. The run time shows the
cost of counting.

## Time complexity

O(1) for each count, O(names) for each block.

## Space complexity

O(names).

## Trade-offs

- Counting takes a lock. In an inner loop, count once per batch, with the size of the batch.
- Exact expectations break when the data changes. Use ranges for figures that may vary.
- If the result itself is compared with a known answer, that finds skipped work as well.

## Limitations

- The counts say that work was done, not that it was right.
- Work of other threads during the block is included when they share the counter.
- `counting` is for plain functions: a coroutine function returns before its work is done. Call
  `add` inside of the coroutine.
- A call that raises is not counted by `counting`.
- `WorkMissing` is an `AssertionError`. An exception of the block passes through unchanged.
- `ValueError` for a negative amount, an impossible range or a block without expectations.

## Tests

`tests/measurement/effect_counters` checks exact and open expectations, that every mismatch is
named, that earlier work does not count, errors of the block, and that no count is lost between
threads.
