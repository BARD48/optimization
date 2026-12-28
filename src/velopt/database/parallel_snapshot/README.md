# A consistent export with several readers

`database.parallel_snapshot`

## Problem

An export must show all tables as they were at one moment; otherwise there are payments without an
order. One connection in one `REPEATABLE READ` transaction does that, but it reads the tables one
after the other. Several connections are quicker, and each of them sees another moment.

## When to use it

- Several tables, or several parts of a large one, are read for a backup, a search index or a
  report, and must fit together.
- The server has processors and disks to spare, and one of them is the limit now.

## Approach

PostgreSQL can pass on what a transaction sees. The first connection begins a transaction, exports
its snapshot and gets a name for it. The others begin theirs with `SET TRANSACTION SNAPSHOT` and
that name, and see exactly the same rows. The first transaction must be open while the others start.
Here it stays open to the end, and reads as well.

## Baseline implementation

[baseline.py](baseline.py) copies the tables one after the other in one transaction.

## Optimized implementation

[optimized.py](optimized.py), `export_tables(connect, tables, open_sink, *, readers=4)`, locks the
tables against `TRUNCATE`, `DROP` and `ALTER` first, then exports the snapshot, starts the other
readers and hands out the tables, the largest first. It returns the number of rows of each table. If
one reader fails, the others stop, every connection is closed and the first error is raised.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import io
import os

import psycopg

from velopt.database import export_tables

counts = export_tables(
    connect=lambda: psycopg.connect(os.environ["VELOPT_TEST_DSN"]),
    tables=["pg_catalog.pg_class", "pg_catalog.pg_type"],
    open_sink=lambda table: io.BytesIO(),  # or open(folder / table, "wb")
    readers=2,
)
print(counts)
```

An export while somebody changes both tables: `velopt demo database.parallel_snapshot`.

## Benchmark

```bash
velopt bench database.parallel_snapshot --quick
```

Six tables with long texts go into a checksum, with one reader and with four. Row counts and
checksums must be equal. It needs a server and is skipped without one. Reader and server share one
machine here, and then the reader is often the limit: more of them can gain nothing or lose. Measure
with your own tables and server before you use it.

## Time complexity

The work of the server is the same, O(rows), plus one connection for each reader. The time cannot be
shorter than that of the largest table.

## Space complexity

O(readers): rows are passed on one by one.

## Trade-offs

- For little data the additional connections cost more than they save.
- The export takes connections and processor time from everybody else while it runs.
- The readers are Python threads. When the rows are small and the server is quick, handling them in
  Python is the limit, and more readers do not help much; use processes, or `pg_dump --jobs`, which
  works in the same way.

## Limitations

- One table is read by one reader. A table that is larger than all others together needs to be split
  by a key.
- The snapshot is held to the end: old row versions stay in the whole database for that time. So do
  the locks, and a waiting `ALTER TABLE` blocks everybody behind it.
- `connect` and `open_sink` are called from several threads.
- Sinks that were finished before an error keep their data; the caller must remove it.
- Works for tables and views of one database. A dot in a name separates schema and table.
- A standby server can export a snapshot too, but may cancel long readers.

## Tests

`tests/database/parallel_snapshot` compares the bytes with a serial export, changes all tables in
the middle of an export, tries to empty them, and checks that a failing sink, a failing connection
and an unknown table end everything and leave no session.
