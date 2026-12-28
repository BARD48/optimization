# Batches from one cursor

`database.batched_cursor`

## Problem

`fetchall()` turns a whole result into Python objects before the first row is used. The peak grows
with the table, although the work looks at one row, or one batch, at a time.

## When to use it

- Exports, re-indexing, checks: every row is read once, in order, and then no longer needed.
- The result is large or its size is not known.
- The rows must belong together, as of one moment.

## Approach

Let the statement run while its rows are used. One statement sees one state of the database, so
nothing changes between two batches, which a loop of `LIMIT ... OFFSET` queries cannot promise.

## Baseline implementation

[baseline.py](baseline.py) fetches everything and cuts the list into batches.

## Optimized implementation

[optimized.py](optimized.py) is a generator around `cursor.fetchmany(size)`. The cursor is closed
when the rows end, when an error is raised, and when the caller stops early.

## Usage

```python
import sqlite3
from contextlib import closing

from velopt.database import iter_batches

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, note TEXT)")
connection.executemany("INSERT INTO entries (note) VALUES (?)", [("a",), ("b",), ("c",)])

with closing(
    iter_batches(connection, "SELECT id, note FROM entries ORDER BY id", size=2)
) as batches:
    for batch in batches:
        print(batch)
connection.close()
```

`closing` matters when the loop may end early and the cursor must be gone at a known point.

## Benchmark

```bash
velopt bench database.batched_cursor --quick
```

Both variants compute a checksum over a wide table. Compare the Python peak and `rows_held`; the
time is secondary, because every row is read either way.

## Time complexity

O(rows) for both.

## Space complexity

O(`size`) rows, against O(rows) for the baseline. If the query has to sort without an index, the
database keeps the sorted rows itself, in memory or in a temporary file.

## Trade-offs

- For a few hundred rows `fetchall()` is just as good and simpler.
- The statement stays open while you work. In SQLite's rollback journal mode that keeps writers from
  committing; in WAL mode they carry on, but the log cannot be shortened past the open reader.
- If the work per batch is slow (network calls), a long-open read can hurt more than the memory it
  saves. Then read keys in pages, each with its own short query: `database.keyset_pages`.
- Other databases: the idea carries over, but a client driver may still fetch the whole result.
  PostgreSQL needs a server-side cursor inside a transaction for the same effect.

## Limitations

- `size` below 1 raises `ValueError` at the call; an error in the SQL is raised with the first batch.
- Changing the tables being read through the same connection during the walk gives unspecified
  results. Use a second connection, or collect the changes.
- One thread at a time, the one that may use the connection. There is no async version.

## Tests

`tests/database/batched_cursor` compares with the baseline for sizes around the batch limit, and
covers empty results, an unchanged view while another connection writes, a closed cursor after
an early exit and after an error, and a peak that does not grow with the result.
