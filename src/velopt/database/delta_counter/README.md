# A counter made of changes

`database.delta_counter`

## Problem

"How many likes, open jobs, bytes used?" can be counted from the rows each time, which gets slower
with every row. Or a number is kept in one row and updated with each write; then all writers of a
popular key wait for that row until the one before them has committed.

## When to use it

- The number is read often and the history is long.
- Many writers change the same key at the same time, on a database that locks rows.
- The number must be exact and change together with the data it counts.

## Approach

Split the number: a total, and a list of changes since. A writer appends a change, which never
collides with another writer. A reader adds the few open changes to the total. A periodic fold moves
the changes into the total.

## Baseline implementation

[baseline.py](baseline.py) has both usual ways: `RecountCounter` adds up all events for each read,
`HotRowCounter` updates one row per key.

## Optimized implementation

[optimized.py](optimized.py):

- `add` inserts one row, in the caller's transaction.
- `value` reads the total and the open changes with one statement, so a fold that commits in between
  cannot be half visible.
- `fold` adds the changes to the totals and deletes them in one transaction. After a crash there are
  either the old changes or the new totals.

## Usage

```python
import sqlite3

from velopt.database import DeltaCounter

connection = sqlite3.connect(":memory:")
likes = DeltaCounter(connection, "likes")
likes.create()
likes.add("post 1")
likes.add("post 1", 5)
connection.commit()
print(likes.value("post 1"), likes.fold(), likes.value("post 1"))
connection.close()
```

Call `fold()` from a scheduled job, or after every so many `add` calls.

## Benchmark

```bash
velopt bench database.delta_counter --quick
```

A few hundred changes and reads on counters with a long history. There is one writer, so the figures
show the cost of the work, not the waiting.

## Time complexity

`add` O(log changes), `value` O(open changes of the key), `fold` O(open changes). Recounting reads
O(all events of the key).

## Space complexity

One row per key and one per open change. The events themselves need not be kept for the number.

## Trade-offs

- **In SQLite one row per key is as good or better.** SQLite lets one writer in at a time anyway, so
  there is no row to fight over. Deltas pay off on databases that lock single rows, such as
  PostgreSQL or MySQL, with many writers for few keys.
- Without folds the list of changes grows and reads slow down with it.
- If an estimate is enough, a number refreshed by a job every few minutes is simpler.
- Recounting has one advantage: it cannot be wrong. Compare the counter with it now and then.

## Limitations

- Whole numbers only. A wrong type raises `sqlite3.IntegrityError`, as does the key `None`.
- `add` does not commit. A change that is rolled back is not counted.
- `fold` starts with `BEGIN IMMEDIATE` if no transaction is open, and may wait up to the
  connection's `timeout` for another writer.
- An object is for one connection, and so for one thread at a time.
- On PostgreSQL write the fold as one statement, `WITH moved AS (DELETE ... RETURNING ...) INSERT
  ... SELECT ... FROM moved`: there, new changes can arrive between two statements.

## Tests

`tests/database/delta_counter` compares with a recount after random sequences of changes, rollbacks
and folds; interrupts a fold at each step of its execution; and lets several threads add while
another one folds.
