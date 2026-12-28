# One row more than the cap

`database.limit_plus_one`

## Problem

A result is capped to protect the program: at most 1,000 rows. If exactly 1,000 come back, were
there more? Often nobody asks, and a report silently lacks rows. Or a second query counts all
matches, which costs as much as the query without the cap.

## When to use it

- Any query with a safety limit whose caller must know when it was hit.
- "Show more" buttons and "more than 100 results" hints, where the exact number is not needed.

## Approach

Ask for one row more than wanted. If it comes, there is more; drop it.

## Baseline implementation

[baseline.py](baseline.py) runs `SELECT count(*)` over the query and then the query with its limit.

## Optimized implementation

[optimized.py](optimized.py) appends `LIMIT cap + 1` to the query and returns the pair `(rows,
more)`. The rows and the flag come from one statement, so they cannot disagree, as two queries can
when a row is written in between.

## Usage

```python
import sqlite3

from velopt.database import fetch_capped

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY, amount INTEGER)")
connection.executemany("INSERT INTO entries (amount) VALUES (?)", [(n,) for n in range(10)])

query = "SELECT id FROM entries WHERE amount >= :low ORDER BY id"
rows, more = fetch_capped(connection, query, {"low": 5}, cap=3)
print(rows, more)
print(fetch_capped(connection, query, {"low": 5}, cap=5).more)
connection.close()
```

## Benchmark

```bash
velopt bench database.limit_plus_one --quick
```

A hundred rows of a filter that half of a table meets. `vm_steps` counts the instructions the
database executed.

## Time complexity

O(cap) if rows arrive in the wanted order. If the query has to sort, both ways read every match, but
the baseline does so twice.

## Space complexity

`cap + 1` rows.

## Trade-offs

- It tells that there is more, not how much more. If people need the number, count; if a rough one
  is enough, count with a cap of its own.
- When nearly all results are below the cap, the count was cheap as well, and the gain is one round
  trip.

## Limitations

- The query must not have a `LIMIT` (`sqlite3.OperationalError`) or end with a semicolon
  (`sqlite3.ProgrammingError`, before Python 3.12 `sqlite3.Warning`).
- Without `ORDER BY` over something unique, which rows are cut is left to the database.
- `sql` is trusted text from the program; pass values in `parameters`.
- The query runs to the cap only. An error that a later row would cause goes unseen.
- Other databases: the same everywhere; the syntax may be `FETCH FIRST n ROWS ONLY` or `TOP n`.

## Tests

`tests/database/limit_plus_one` checks the flag at one below, at and one above the cap, and at 0;
compares with counting for sorted, joined, grouped and combined queries; and checks that a query
with a limit, semicolon or trailing comment is not cut wrongly.
