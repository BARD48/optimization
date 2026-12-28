# An index for the rare rows only

`database.partial_index`

## Problem

A query for the few failed jobs, unsent messages or open cases reads every row of a wide table to
find them. A normal index on the state column helps the query, but it stores an entry for each of
the many rows nobody asks for, and each insert has to maintain it.

## When to use it

- The query always has the same condition, and few rows meet it.
- The table is large or its rows are wide.
- Rows enter and leave the rare state, but most of them stay in the common one.

## Approach

Create an index that has the condition inside: `CREATE INDEX ... WHERE state = 'failed'`. The
database uses it for queries that visibly contain the same condition.

## Baseline implementation

[baseline.py](baseline.py) is the plain query. The optimized way runs the same query.

## Optimized implementation

[optimized.py](optimized.py) first counts how many rows meet the condition and refuses, with
`NotSelective`, when they are more than `max_share` of the table. Then it creates the index under a
name made from the table, the columns and the condition, so that calling it at every start is safe
and does no work after the first time.

## Usage

```python
import sqlite3

from velopt.database import ensure_partial_index

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, created INTEGER, state TEXT)")
connection.executemany(
    "INSERT INTO jobs (created, state) VALUES (?, ?)",
    [(n, "failed" if n % 100 == 0 else "done") for n in range(1000)],
)
index = ensure_partial_index(connection, "jobs", ["created"], "state = 'failed'")
query = f"SELECT id, created FROM jobs WHERE {index.condition} ORDER BY created LIMIT 3"
print(connection.execute(query).fetchall())
print(connection.execute(f"EXPLAIN QUERY PLAN {query}").fetchall()[0][-1])
connection.close()
```

Put the columns you sort by, or also filter by, in the index; then the rare rows come out in order.

## Benchmark

```bash
velopt bench database.partial_index --quick
```

The same query without an index, with an ordinary index on the state, and with the partial index.
`index_pages` is what the index adds to the database.

## Time complexity

O(rare rows) with the index, O(rows) without. Creating it reads the table twice: to count and to
build.

## Space complexity

O(rare rows) for the partial index, O(rows) for an ordinary one.

## Trade-offs

- An ordinary index answers this query about as fast. The partial one wins in size and in writes, and
  loses when other states are asked for too.
- When many rows meet the condition, going through an index and then to each row costs more than
  reading the table. That is what `max_share` guards; it is measured once, when the index is made.
- Each further index is maintained by every write that touches its rows.

## Limitations

- The query must repeat the condition as it was written. `state IN ('failed')`, or
  `state = ?` with a parameter, may not be recognised: the plan is made before the value is known.
  Check with `EXPLAIN QUERY PLAN`.
- `condition` goes into the SQL text. Write it in the program; never build it from user input.
- SQLite allows no parameters, subqueries or functions with changing results in the condition.
- `NotSelective` is a `ValueError`; a bad name raises `ValueError`, an unknown column
  `sqlite3.OperationalError`. In all cases no index is made.
- Two processes that create the same index at once: one may get `sqlite3.OperationalError`.
- Other databases: PostgreSQL has partial indexes with the same rule, SQL Server calls them filtered
  indexes, MySQL has none. PostgreSQL offers `CREATE INDEX CONCURRENTLY` to build without blocking
  writers.

## Tests

`tests/database/partial_index` compares rows with and without the index, incl. NULL and empty
tables, reads the query plan to see that the index is used, that a differently written condition is
not served, that the index follows changes, and covers the share limit, repetition and refused names.
