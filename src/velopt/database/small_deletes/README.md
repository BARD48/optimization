# Delete in small batches

`database.small_deletes`

## Problem

A clean-up deletes a million old rows with one statement. Until it is finished, its locks are held:
in SQLite nobody else can write at all. The log grows by the size of the whole delete. If the job is
stopped after most of the work, everything is rolled back.

## When to use it

- Clean-up, retention and archive jobs over many rows.
- Other writers must go on working.
- It is fine if the rows disappear in portions.

## Approach

Walk the table by its key. Find the end of the next thousand matching rows, delete up to there, commit,
and go on from that place. Between two batches nothing is locked.

## Baseline implementation

[baseline.py](baseline.py) is one `DELETE` in one transaction.

## Optimized implementation

[optimized.py](optimized.py):

- The end of a batch is looked up by a read, before the write transaction begins. A long stretch of
  rows that stay is passed without holding a lock.
- Each search starts after the last batch, so rows that stay are read once, not once per batch.
- `progress` is called between batches; it may sleep, print or measure. `stop` ends the job between
  two batches.

## Usage

```python
import sqlite3

from velopt.database import delete_in_batches

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, day INTEGER)")
connection.executemany("INSERT INTO events (day) VALUES (?)", [(n % 10,) for n in range(100)])
connection.commit()

deleted = delete_in_batches(
    connection,
    "events",
    "day < :day",
    {"day": 5},
    key="id",
    size=20,
    progress=lambda done: print(done, "so far"),
)
print(deleted)
connection.close()
```

With several processes, pass `stop=event.is_set` to end the job cleanly, and let `progress` wait a
few milliseconds so that waiting writers get their turn.

## Benchmark

```bash
velopt bench database.small_deletes --quick
```

The older half of a log is deleted. `rows_in_largest_transaction` is the point; the total time of the
batches is usually a little higher.

## Time complexity

O(rows) for one walk by key, plus one commit for each batch.

## Space complexity

The log needs room for one batch at a time instead of all rows.

## Trade-offs

- It is not meant to save time. There are more commits, and each batch is searched and then deleted.
  Where every commit waits for the disk, the whole job takes longer.
- Readers can see the state between two batches. If the rows must vanish at once, use one
  transaction, or mark them first and delete them later.
- The walk follows the key and not an index on the condition. If very few rows match, a single
  `DELETE` through that index is short anyway.
- To drop nearly everything, copying the rest to a new table is faster. To drop whole periods
  regularly, use partitions where the database has them.

## Limitations

- An open transaction raises `RuntimeError`. That includes connections with `autocommit=False`, which
  always have one open.
- `key` must be unique and not NULL. The default `rowid` does not exist in `WITHOUT ROWID` tables;
  name their key.
- If the table is locked by another writer beyond the connection's `timeout`,
  `sqlite3.OperationalError` is raised; the finished batches stay. Call again.
- Rows that begin to match behind the current place during the job are not deleted by this call.
- Foreign keys with `ON DELETE CASCADE` can make a batch much larger than `size`.
- The file does not shrink by itself; SQLite reuses the space.
- Other databases: the same walk. In PostgreSQL the deleted rows still have to be vacuumed.

## Tests

`tests/database/small_deletes` compares with one delete for random rows, keys and batch sizes; writes
from a second connection between the batches; stops, fails and resumes; and checks that no
transaction is left open and that rows which stay are read once.
