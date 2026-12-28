# Explain what the code really sends

`database.capture_statements`

## Problem

A query is slow, so somebody copies it into a tool, types some values and reads the plan. The copy
is not what the program sends: a condition is added by an `if`, a function wraps a column, the
values have other types, and next month the code has changed and the copy has not.

## When to use it

- A plan is to be judged, or guarded by a test, for a query that the program builds itself.
- You want to know which statements one call of a function sends, and how many.

## Approach

Let the real code run, on a stand-in for its connection. Pass every statement on to the database,
but explain it first, with its real values. Roll everything back at the end.

## Baseline implementation

[baseline.py](baseline.py) explains a list of statements that were pasted from somewhere.

## Optimized implementation

[optimized.py](optimized.py):

1. `record_statements` opens a transaction and calls your function with a `CapturingConnection`.
   That has the methods of a `sqlite3.Connection`, records each statement in order, explains it at
   that moment and runs it.
2. `commit`, `rollback`, `with connection:` and the words `BEGIN` and `COMMIT` are played on a
   savepoint. The code sees what it expects, and nothing becomes permanent. An authorizer refuses
   any other way to end the transaction.
3. Each `Captured` holds the text, the values and the plan as steps with a depth.
   `step.is_full_scan` finds the ones that read a whole table.
4. Printing shows the types of the values, never the values: they may be somebody's data.

## Usage

```python
import sqlite3

from velopt.database import record_statements

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE task (id INTEGER PRIMARY KEY, state TEXT)")


def close_all(db, state):  # the code to look at
    with db:
        db.execute("UPDATE task SET state = 'closed' WHERE state = ?", (state,))


for statement in record_statements(connection, lambda db: close_all(db, "open")):
    print(statement)  # the text, the types of its values, and its plan
    print([step.detail for step in statement.plan if step.is_full_scan])
connection.close()
```

In a test, assert that no step of a hot function `is_full_scan`.

For PostgreSQL, subclass the driver's cursor to record in the same way, and explain inside a
transaction that is rolled back; `database.full_cost_plan` shows that part.

## Benchmark

```bash
velopt bench database.capture_statements --quick
```

A small program sends three queries, and a notebook holds three copies, of which one is out of date.
The plans of the two good copies must equal the captured ones. `explained_as_sent` counts the plans
that belong to exactly what the program sends.

## Time complexity

Each statement is planned twice and run once.

## Space complexity

O(statements), with their values.

## Trade-offs

- **The code really runs.** For a query that takes minutes, or a function that also sends mail, the
  pasted copy is the gentler tool. Only the database is rolled back.
- To see what happens in a running program, use the database's own log or statistics. This is for
  one call at a time.

## Limitations

- Code that checks `isinstance(connection, sqlite3.Connection)`, or opens its own connection, cannot
  be captured.
- `executemany` is recorded once, with the first row's values.
- The plan depends on the data and the statistics of the database you use. An empty test database
  may be planned differently from a full one.
- What a transaction does not cover is not undone: settings of the connection, attributes such as
  `row_factory`, and an authorizer that was set before (it is removed).
- `VACUUM` and a change of the journal mode fail, as in any transaction.
- An error of the code is raised after the rollback; nothing is returned then.
- One connection, one thread. A write in the captured code holds the write lock until the end.

## Tests

`tests/database/capture_statements` runs functions that write, commit, roll back and fail, and
checks that the file is untouched, that the code sees its own changes, that order and values are
right and values never appear in the output, and that plans tell an index from a full scan.
