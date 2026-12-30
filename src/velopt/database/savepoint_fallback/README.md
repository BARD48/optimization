# A savepoint around the fast way

`database.savepoint_fallback`

## Problem

A transaction has done some work and now tries a fast statement that can fail: a bulk insert that may
hit a duplicate, a query that needs an extension, a statement with a short time limit. If it fails,
the transaction is broken or half written, so the program rolls back and does everything again on
the slow path, the work that was fine included.

## When to use it

- A fast way exists that fails now and then, for a known reason, and a slower one that always works.
- Work was done in the same transaction before.

## Approach

Set a savepoint, try the fast way, and on a known error go back to the savepoint and take the slow
way. The transaction and all that was done before stay.

## Baseline implementation

[baseline.py](baseline.py) rolls the whole transaction back and repeats it with the slow step.

## Optimized implementation

[optimized.py](optimized.py):

- Only the listed errors lead to the slow way. Everything else is raised, after the savepoint was
  rolled back, so the caller finds the transaction as it was.
- `BaseException`s, that is `KeyboardInterrupt` or a cancelled task, cannot be listed.
- Some errors make the database end the whole transaction. Then the slow way would run without the
  earlier work, so the original error is raised.
- Without an open transaction the savepoint opens one, and its release commits.

## Usage

```python
import sqlite3

from velopt.database import with_fallback

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE labels (name TEXT PRIMARY KEY)")
labels = [("red",), ("green",), ("red",)]


def bulk(c):
    c.executemany("INSERT INTO labels VALUES (?)", labels)
    return "bulk"


def one_by_one(c):
    c.executemany("INSERT INTO labels VALUES (?) ON CONFLICT DO NOTHING", labels)
    return "one by one"


print(with_fallback(connection, bulk, one_by_one, on=sqlite3.IntegrityError))
print(connection.execute("SELECT count(*) FROM labels").fetchone())
connection.close()
```

## Benchmark

```bash
velopt bench database.savepoint_fallback --quick
```

Rows are written, then a bulk insert fails. The baseline writes the rows again. `rows_written`
counts all rows written, undone ones included.

## Time complexity

O(failed attempt + slow way), against O(failed attempt + slow way + all earlier work).

## Space complexity

The database keeps what is needed to undo the attempt.

## Trade-offs

- If the fast way fails most of the time, go slow at once.
- If a single statement can do the job, such as `INSERT ... ON CONFLICT`, no fallback is needed.
- When nothing was done before in the transaction, repeating it costs nothing extra.
- A savepoint is cheap but not free. Do not set one for each row of a large loop.

## Limitations

- `fast` and `slow` must not commit or roll back, and must use the given connection.
- Effects outside the database, such as a sent message, are not undone.
- `on` accepts subclasses of `Exception` only, otherwise `ValueError`.
- An error of `slow` is raised with the transaction back at the state before the call.
- Not for several threads at once on one connection. In async code, use the same steps with an
  async driver; cancellation must roll back to the savepoint there as well.
- Other databases: in PostgreSQL any error blocks the transaction until it is rolled back to a
  savepoint, so this is the only way to go on. SQLite undoes a single failed statement by itself;
  the savepoint is needed when the fast way has several.

## Tests

`tests/database/savepoint_fallback` checks that earlier work is kept and half of a failed attempt is
not; that other errors, cancellation and errors of the slow way pass through with the transaction
intact; behaviour with and without an open transaction, nested calls, and a transaction the
database ended itself; and equality with the full retry.
