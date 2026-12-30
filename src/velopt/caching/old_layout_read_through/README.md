# Read through to the old layout

`caching.old_layout_read_through`

## Problem

A new version writes cache keys in another format, or entries with another structure. Nothing that
was cached before is found any more, so the first hour after the upgrade is as slow as the first
hour of the service, and the old entries still take up room.

## When to use it

- Entries are costly to compute, and the old ones are still right.
- An old entry holds enough to make a new one from it, or at least to tell when it does not.

## Approach

A miss in the new place looks into the old one. If the entry can be converted, it is stored in the
new layout and dropped from the old place. What is used moves over by itself; the rest is given up
when room is needed, on a date, or when nothing is found there any more.

## Baseline implementation

[baseline.py](baseline.py) starts with an empty cache of the same size in bytes.

## Optimized implementation

[optimized.py](optimized.py), `LayoutMigration`:

1. `old_key` gives the old name of a key, and `convert` makes the new entry. `convert` returns
   `None` when the old entry does not surely mean the same, for example because the old key left out
   something the result depends on. That is a miss.
2. An exception from `convert`, or from reading the old entry, means that the entry is damaged. It
   is removed, and the call is a miss.
3. `set` and `delete` also remove the old entry of the key. Otherwise a stale old value would come
   back as soon as the new one had to make room.
4. One budget covers both places. Old entries go first, then new ones by last use.
5. Nothing is ever written to the old place.
6. The migration ends on the date `until`, when the old place is empty, or after `quiet_after`
   misses in a row without a hit there. The rest of the old entries is then removed.

## Usage

```python
import json
from velopt.caching import LayoutMigration

old = {"user:7": b'{"n": "Ada", "lang": "en"}', "user:8": b'{"n": "Bo"}'}


def convert(key, entry):
    fields = json.loads(entry)
    if "lang" not in fields:
        return None  # cannot say what the new entry would be
    return json.dumps([fields["n"], fields["lang"]]).encode()


cache = LayoutMigration(
    {},
    old,
    old_key=lambda key: f"{key[0]}:{key[1]}",
    convert=convert,
    budget=1_000_000,
    until=1_900_000_000,  # seconds since 1970
)
print(cache.get(("user", 7)))  # carried over
print(cache.get(("user", 8)))  # None: compute it, then call cache.set
print(cache.stats())
```

Once `cache.active` is false everywhere, remove `LayoutMigration` and keep the new mapping.

Run the example with `velopt demo caching.old_layout_read_through`.

## Benchmark

```bash
velopt bench caching.old_layout_read_through --quick
```

The first requests after an upgrade, with the same budget for both variants. All answers must be
equal; `computed` is how many entries were made anew. Computing is some hashing here, so the gain in
time on your side depends on what your entries cost.

## Time complexity

O(1) for a lookup, plus one conversion for each entry that is carried over. The start looks at every
entry once to weigh it.

## Space complexity

`budget` for both places together, plus a small record for each entry.

## Trade-offs

- While old entries are there, new ones have less room. If the budget is tight, old entries are
  pushed out before anybody asks for them, and little is gained.
- The converter is code that has to be right and lives for a few weeks only. If entries are cheap,
  an empty start is the better choice.
- An old entry serves one new key. If several new keys share an old name, the first one to be
  converted takes it.

## Limitations

- **When in doubt, `convert` must return `None`.** A wrong conversion stays in the cache like a
  right one.
- `None` means "no entry" and cannot be stored as one.
- After going back to the previous version, entries that were carried over are missing from the old
  place. That is a miss and not an error.
- The object must be the only one that changes the two mappings. Two processes on the same files
  need a lock of their own around it.
- Emptying the old place at the end is one call of its `clear()`. If that is slow, let an adapter
  do it in the background.
- Entries do not expire here. `ValueError` for a budget below 1 or one mapping given twice; errors
  of the new mapping reach the caller.
- Safe between threads. `convert` runs outside the lock, so two threads may convert the same entry;
  one result is kept. No method waits for anything, but adapters for files block in async code.

## Tests

`tests/caching/old_layout_read_through` covers entries that are different, damaged or unreadable,
the shared budget, all three ways to end, changes during a conversion, threads, and random steps
against the baseline. The old place in the tests counts writes to it: there are none.
