# Shared strings

`memory.shared_strings`

## Problem

Decoding, splitting and parsing make a new string object for every cell. A column with a few
different values then holds the same text many thousand times.

## When to use it

- Values repeat a lot: states, cities, units, tags, user agents, file types.
- The strings are held for long. For strings that die at once, sharing saves nothing.

## Approach

Keep a table from each value to the first object that had it, and use that object from then on.
Give the table a bound and the lifetime of the load or container it serves.

## Baseline implementation

[baseline.py](baseline.py) keeps every string as it was made.

## Optimized implementation

[optimized.py](optimized.py), `StringPool`:

1. `share(value)` returns the equal object the pool knows, or remembers `value` and returns it.
2. Only exact `str` and `bytes` are taken. They cannot change, so sharing them is invisible.
3. When `max_entries` values are known, new ones come back unshared. The result stays right.
4. The pool holds the only extra references. When it is dropped, strings nobody uses are freed.

`sys.intern` is the built-in relative. Its table belongs to the whole process, has no bound, and
some Python versions never empty it, so it is no place for data from outside.

## Usage

```python
from velopt.memory import StringPool

pool = StringPool(max_entries=10_000)
rows = [line.split(",") for line in ("1,open", "2,open", "3,closed")]
rows = [(key, pool.share(state)) for key, state in rows]

assert rows[0][1] is rows[1][1]
del pool  # the load is over; the shared strings live as long as the rows
```

Run the example with `velopt demo memory.shared_strings`.

## Benchmark

```bash
velopt bench memory.shared_strings --quick
```

Rows with one unique and two repeating columns are decoded. `held_bytes` counts the rows and every
string once; that is the point of the comparison, not the time.

## Time complexity

One hash and one lookup for each value, O(length of the value).

## Space complexity

One object for each different value, plus one table entry for each until the pool is dropped.

## Trade-offs

- For columns where nearly all values differ, the table only costs. Share the columns that repeat.
- The string is still made before it is looked up, so the peak of the parser itself is unchanged.
- One-character strings from the Latin-1 range are shared by CPython already.

## Limitations

- First come, first kept: a full table does not learn values that become frequent later.
- Code that tells strings apart by `is` or `id` sees a difference; such code is wrong anyway.
- Anything but an exact `str` or `bytes` raises `TypeError`, also `None` and subclasses.
- Safe between threads: all of them get the same object, and the bound holds.

## Tests

`tests/memory/shared_strings` covers equality, identity, the bound, refused types, `str` next to
`bytes`, freeing after the pool is gone, and threads that share the same values at once.
