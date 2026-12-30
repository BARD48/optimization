# Load through a staging table

`database.disposable_staging`

## Problem

An import writes its rows one by one into a live table. Each row is a statement, updates every index
and holds its locks until the import ends. If it breaks off halfway, either everything is lost or
nobody knows what is in.

## When to use it

- Thousands of rows or more arrive at once, in a table that others use at the same time.
- The source can be read again, and the rows have a key.

## Approach

Two steps. The rows first go into a table that nobody else sees, without indexes and without a
write-ahead log. Then the server moves them, batch by batch, each a short transaction. What is in
the staging table may be lost at any moment, because only the source counts until a batch is moved.

## Baseline implementation

[baseline.py](baseline.py) sends one `INSERT ... ON CONFLICT DO NOTHING` for each row, with
`executemany`, in one transaction.

## Optimized implementation

[optimized.py](optimized.py):

1. Drops staging tables of runs that no longer exist. A run holds an advisory lock on the name of
   its table for as long as its session lives, so a free lock means that the run is gone.
2. Creates an `UNLOGGED` table under a new random name, and lets the server plan the later
   `INSERT`, so that a wrong column or key shows before the load.
3. Loads by `COPY` and runs `ANALYZE`.
4. Moves a range of pages at a time with `INSERT ... SELECT ... ON CONFLICT DO NOTHING`. The range
   needs no index. Within a batch the rows go in by key.
5. Drops the table in every case.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import load_through_staging

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("CREATE SCHEMA IF NOT EXISTS velopt_usage")
    connection.execute("CREATE TABLE velopt_usage.item (id bigint PRIMARY KEY, name text)")
    try:
        for count in (1000, 1200):
            rows = ((n, f"item {n}") for n in range(count))
            print(
                load_through_staging(
                    connection, "velopt_usage.item", ["id", "name"], rows, key=["id"]
                )
            )
    finally:
        connection.execute("DROP SCHEMA velopt_usage CASCADE")
```

## Benchmark

```bash
velopt bench database.disposable_staging --quick
```

Rows go into a table with three indexes that has a tenth of them already. The totals of the table
must be equal. It needs a server and is skipped without one.

## Time complexity

O(rows x indexes) in the live table either way. What falls is the work per row around it: a
statement, its answer and a lookup of the plan.

## Space complexity

The rows exist twice until the end, once in the staging table. Memory of the program is one row.

## Trade-offs

- **The import is no longer one transaction.** Others see the first batches before the last. If they
  must not, move everything at once with a large `batch_pages`, or use a plain `COPY` into the live
  table where no key can collide (`database.bulk_copy`).
- A temporary table does the same with less code and leaves nothing behind. Unlogged is the choice
  when somebody else should be able to look at the rows during the run, or when the server is to use
  its shared memory and parallel plans for them.
- Below some hundred rows, creating and dropping a table costs more than it saves.
- For an empty live table, building the indexes afterwards gains more: `database.index_after_load`.

## Limitations

- Existing rows are left as they are, also if the new row differs. `database.diff_write` compares.
- Which one of two rows with one key is stored is not defined.
- The role needs the right to create tables in the schema of the live table. Leftovers of roles that
  it does not belong to stay.
- Advisory locks belong to a session. Behind a pooler in transaction mode this does not work.
- On a standby server an unlogged table cannot be read.
- Constraints, defaults and triggers of the live table act when the rows are moved. A row that
  violates one stops the run at its batch; the batches before it stay.
- `ValueError` for a connection inside a transaction or without autocommit, `psycopg.Error` from the
  server. After an error the connection can be used, unless it is broken.

## Tests

`tests/database/disposable_staging` compares with the baseline over random rows, checks from another
connection that the live table is untouched during the load and that only the staging table is
unlogged; breaks runs off by an error in the source, by a bad value, by a cut connection and in the
middle of the move, and repeats them; and lets runs overlap.
