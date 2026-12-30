# Related reads from one moment

`database.single_snapshot_reads`

## Problem

A page needs several related facts: a balance and its bookings, a list and its total, a document and
its rights. Each comes from its own query, often on its own connection. If somebody commits in
between, the answers belong to different moments and contradict each other. Such errors are rare
and hard to repeat. Each connection also costs a trip to the pool.

## When to use it

- Two or more queries answer one question or fill one page.
- The answers must fit together, or are compared with each other.
- Others write at the same time.

## Approach

Run the queries in one read transaction that keeps one snapshot. If they can be written as one
statement, that is as good: a single statement always sees one state.

## Baseline implementation

[baseline.py](baseline.py) opens a connection for each query.

## Optimized implementation

[optimized.py](optimized.py) offers `read_together`, which takes named queries and returns the rows
of each. It opens a deferred transaction, which takes no write lock, and always ends it. With a
transaction already open, the queries join it.

## Usage

```python
import sqlite3

from velopt.database import read_together

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE bookings (account INTEGER, amount INTEGER)")
connection.executemany("INSERT INTO bookings VALUES (?, ?)", [(1, 5), (1, 7), (2, 9)])
connection.commit()

page = read_together(
    connection,
    {
        "all": "SELECT count(*) FROM bookings",
        "own": ("SELECT amount FROM bookings WHERE account = ? ORDER BY amount", (1,)),
    },
)
print(page)
connection.close()
```

## Benchmark

```bash
velopt bench database.single_snapshot_reads --quick
```

While each page asks its questions, another connection commits a booking before every one of them.
`disagreeing_pages` counts the pages whose balance differs from the sum of the bookings, and
`connections` the connections opened. The agreement is the point; time comes second.

## Time complexity

The queries cost the same. One connection is needed instead of one for each query.

## Space complexity

All rows are held in memory, as with separate queries.

## Trade-offs

- An open snapshot keeps the database from removing old row versions, and in SQLite it keeps the
  WAL file from being reset. Read quickly and do not wait for a network inside.
- One transaction on one connection runs the queries one after the other. Separate connections could
  run them at the same time, at the price of agreement.
- The answer is one consistent moment, not the newest one.

## Limitations

- `SELECT` statements only. A statement without rows raises `ValueError`.
- In SQLite, writers go on during the read only in WAL mode. Otherwise they wait or fail with
  "database is locked".
- A write that builds on the answers needs more: do it in the same transaction, started with
  `BEGIN IMMEDIATE`, or check again when writing.
- With an open transaction, the snapshot is as old as its first read.
- Other databases: an ordinary transaction is not enough in PostgreSQL, since at the default level
  `READ COMMITTED` each statement gets a new snapshot. Use
  `BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY`. MySQL with InnoDB reads from one snapshot at
  its default level.

## Tests

`tests/database/single_snapshot_reads` uses a file database in WAL mode and a second connection that
commits between the queries: separate reads disagree there, this function's never do. It also covers
equality without a writer, parameters, an open transaction with own changes, errors and
interruption without a transaction left behind, and refused statements.
