# Stop on a plateau

`concurrency.plateau_stop`

## Problem

A loop repairs what fails, round after round: tests of generated code, violations in a layout,
errors in a data set. At some point the count stops falling, the loop goes on anyway, and it
delivers its last state although an earlier one was better.

## When to use it

- Each round costs something, and there is a repeatable count of what is still wrong.
- A repair can also break things.

`no_progress_stop` stops a search when rounds bring nothing new; this stops a repair when a count
no longer falls, and returns the best version.

## Approach

Keep the version with the lowest count so far. Stop when that lowest count is older than the
patience, or when nothing fails.

## Baseline implementation

[baseline.py](baseline.py) runs a fixed number of rounds and returns the last version.

## Optimized implementation

[optimized.py](optimized.py): `PlateauStop.run(version, repair, failures)` returns the best
version, its count, the round it came from, the rounds run and the reason for stopping.

## Usage

```python
from velopt.concurrency import PlateauStop

counts = [5, 2, 4, 4, 0]
result = PlateauStop(patience=2).run(0, lambda v: v + 1, lambda v: counts[v])
assert (result.best, result.failures, result.reason) == (1, 2, "plateau")
```

## Benchmark

```bash
velopt bench concurrency.plateau_stop --quick
```

A seeded repair that mends much at first and breaks more with every round, against a fixed number of rounds. Rounds run and failures
left are reported.

## Time complexity

The rounds run, plus one copy for each new best version.

## Space complexity

The working version and the best one.

## Trade-offs

- A repair that improves again after a long flat stretch is cut off; raise the patience.
- A count treats all failures alike.
- Copying a large version at every improvement costs time and memory.

## Limitations

- The count must be deterministic.
- Errors of the repair or the count are raised, and the best version so far is lost with them.
- Raises `ValueError` for a negative count or wrong limits.
- No shared state: thread-safe as far as the given functions are.

## Tests

`tests/concurrency/plateau_stop` covers the plateau, ties, the limit, an immediate end, in-place
repairs and equality with fixed rounds while the count falls.
