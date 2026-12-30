# Reload only when a cheap stamp has changed

`caching.change_stamp`

## Problem

A process keeps a table in memory, rules or settings for example, and must not work with an old
version. So it reads the whole table again and again, only to find that nothing has changed. A
hash over the whole rows does not help much, because all rows must be read to make it.

## When to use it

- Data is read often and changes seldom.
- Callers must see each change at once, so an expiry time is not good enough.
- Each change of a row also changes a small column: a version number, a revision, a digest.

## Approach

Read a few small columns and make a stamp from them. Load the rows only if the stamp differs from
the one that came with the value. Make sure that no column is forgotten.

## Baseline implementation

[baseline.py](baseline.py) has two: `ReloadedValue` loads everything each time, and
`whole_row_stamp` makes a stamp by serialising all columns.

## Optimized implementation

[optimized.py](optimized.py):

1. `stamp_of` takes the values of the covered columns of all rows, sorts them, and hashes them
   with their lengths. A new, a removed and a changed row all give another stamp; the order in
   which rows arrive does not matter.
2. It also takes the list of columns the table has now. A column that is neither `covered` nor
   `ignored` raises `UncoveredColumn`. So whoever adds a column must decide.
3. `StampedValue.get` compares the present stamp with the one that was loaded **together with**
   the value. `load` returns both. A change between the check and the load is seen at the next
   check.

## Usage

```python
import sqlite3
from velopt.caching import StampedValue, stamp_of

database = sqlite3.connect(":memory:")
database.execute("CREATE TABLE setting (name, version, value)")
database.execute("INSERT INTO setting VALUES ('limit', 1, '10')")


def stamp():
    columns = [
        column[0] for column in database.execute("SELECT * FROM setting LIMIT 0").description
    ]
    rows = database.execute("SELECT name, version FROM setting")
    return stamp_of(rows, columns=columns, covered=("name", "version"), ignored=("value",))


def load():
    before = stamp()  # the stamp first, or both in one read-only transaction
    return before, dict(database.execute("SELECT name, value FROM setting"))


settings = StampedValue(stamp, load)
assert settings.get() == settings.get() == {"limit": "10"}
assert settings.loads == 1
database.execute("UPDATE setting SET value = '20', version = version + 1")
assert settings.get() == {"limit": "20"}
database.close()
```

`ignored` says here: `value` never changes without `version`. A trigger in the database can
guarantee it.

## Benchmark

```bash
velopt bench caching.change_stamp --quick
```

A table with long texts is read ten times with one change in between, by loading each time, with a
stamp of whole rows, and with a stamp of two columns. All must see the same content before and
after the change.

## Time complexity

Each check is O(n log n) for n rows, over the small columns only. A load is as expensive as before
and happens once per change, plus the stamp.

## Space complexity

The value and one stamp. During a check the small columns of all rows are held.

## Trade-offs

- The check still touches every row. If the source can give one number that grows with each change
  (a sequence, a log position), use that as the stamp.
- If the data changes between most reads, the stamp is read in addition to the rows, and loading
  each time is cheaper.
- If a delay of some seconds is acceptable, an expiry needs no check at all; see
  [stale_while_refresh](../stale_while_refresh/README.md).

## Limitations

- The stamp sees what the covered columns show. A change that leaves them as they are is missed:
  that is why `ignored` is a promise and not a formality. A count and the latest time stamp are
  **not** enough.
- Values are compared by `repr`. An object whose `repr` contains its address changes the stamp
  each time (too many loads), and one whose `repr` hides a difference is not noticed.
- If rows are read before the stamp, a change in between is lost. Take both from one snapshot, or
  read the stamp first.
- `UncoveredColumn` and other mistakes in the lists are `ValueError`s. Exceptions of `read_stamp`
  and `load` reach the caller, and the old value stays for the next check.
- Thread-safe. The lock is held while the stamp is read and while rows are loaded, so callers wait
  for each other. It blocks; from a coroutine use `asyncio.to_thread`.

## Tests

`tests/caching/change_stamp` applies random inserts, updates and deletes to a real table and
compares the value with a full load after each. It covers undeclared columns, changes between
check, stamp and rows, failures and threads.
