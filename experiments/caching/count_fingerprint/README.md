# Count and latest change as a fingerprint

`caching.count_fingerprint`

**An experiment. It misses changes; use
[change_stamp](../../../src/velopt/caching/change_stamp/README.md).**

## Problem

To find out whether a table has changed, all of it is read and compared. A common shortcut asks
only for the number of rows and the time of the latest change: if both are the same, nothing can
have happened. That conclusion is wrong.

## When to use it

- Only where a missed change does no harm and heals with the next one, for example to refresh a
  display now and then.
- Not for permissions, settings, prices, or anything a decision depends on.

## Approach

Ask the source for `(count, max(updated))`, and load the rows only if the pair differs from the
one that came with the value.

## Baseline implementation

[baseline.py](baseline.py) loads all rows each time.

## Optimized implementation

[optimized.py](optimized.py): `FingerprintedValue` compares the present fingerprint with that of
the value it holds. `fingerprint_of` computes one from times; in a database `SELECT count(*),
max(updated_at)` does it.

The changes it does **not** see:

1. One row is deleted and another inserted whose time is not later than the latest one: a restored
   backup, an import, a corrected mistake. The count and the maximum stay.
2. Two writers overlap. The first takes its time, the second takes a later one and becomes visible
   at once, a reader loads, and then the first becomes visible. Its time is below the maximum that
   is already known.
3. A row is changed without a new time, by hand or by a script.
4. Two changes in the same step of the clock, with a reader in between.

## Usage

```python
from experiments.caching.count_fingerprint import FingerprintedValue, fingerprint_of

rows = {"a": (10, "x"), "b": (20, "y")}


def fingerprint():
    return fingerprint_of(moment for moment, _ in rows.values())


value = FingerprintedValue(fingerprint, lambda: (fingerprint(), dict(rows)))
assert value.get() == rows
del rows["a"]
rows["c"] = (15, "z")
assert value.get() != rows  # the change was missed
```

## Benchmark

```bash
velopt bench caching.count_fingerprint --quick
```

A table is read many times with one change in between, of a kind that the fingerprint sees;
otherwise the results would not be equal and the benchmark would refuse to compare. The third
variant is `change_stamp`.

## Time complexity

One aggregate over the rows, O(n) in most databases, O(1) or O(log n) where an index or a counter
answers it.

## Space complexity

The value and two numbers.

## Trade-offs

- It is cheaper than `change_stamp`, because no row leaves the database. **It is still not
  recommended**: the price is a wrong value that nobody notices, and it appears only when writers
  overlap, so tests seldom find it.
- If one number is wanted, use a counter that the database increases with each change, in the same
  transaction, and lock it so that the numbers become visible in order.

## Limitations

- Misses the changes listed above.
- A time that lies in the future hides all changes until it has passed, except those of the count.
- Exceptions reach the caller, and the old value stays. Thread-safe.

## Tests

`tests/experiments/caching/count_fingerprint` shows the changes that are seen, and proves each of
the misses, together with `change_stamp` finding them.
