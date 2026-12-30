# Mark the minority

`database.inverse_marker`

## Problem

A flag is true for nearly every row: active, current, delivered. To find the others quickly, an index
on the flag is added. It has one entry for every row, nearly all with the same value, takes space in
memory, and every insert maintains it, for the sake of the few rows that differ.

## When to use it

- A flag has one value in the vast majority of rows, and queries look for the rest.
- Rows are inserted often, mostly with the usual value.
- Not all code that writes the flag can be changed.

## Approach

Turn the information around: rows that are different get a marker, usual rows get NULL. A partial
index holds the marked rows only. Triggers derive the marker from the flag on every write path.

## Baseline implementation

[baseline.py](baseline.py) puts an ordinary index on the flag and asks with a condition on it.

## Optimized implementation

[optimized.py](optimized.py) has the class `MinorityFlag`:

- `install()` adds the column `<flag>_rare`, fills it, and creates two triggers and the partial
  index, in one transaction.
- The triggers act only when the marker does not fit the flag. A usual insert therefore writes
  neither the row a second time nor the index.
- `rare(columns)` and `usual(columns)` are the two selections, `mismatches()` counts rows whose
  marker does not fit.

NULL in the flag is not the usual value, so such rows are marked and not lost.

## Usage

```python
import sqlite3

from velopt.database import MinorityFlag

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE accounts (id INTEGER PRIMARY KEY, name TEXT, active INTEGER)")
connection.execute("INSERT INTO accounts (name, active) VALUES ('ada', 1), ('bo', 0), ('cy', 1)")

flag = MinorityFlag(connection, "accounts", "id", "active", usual=1)
flag.install()
connection.execute("UPDATE accounts SET active = 0 WHERE name = 'cy'")
print(flag.rare(["id", "name"]), flag.mismatches())
connection.close()
```

## Benchmark

```bash
velopt bench database.inverse_marker --quick
```

Inserts and updates followed by the question for the rare rows. The point is `index_pages`, the space
the index takes; the time depends on how writes and questions are mixed.

## Time complexity

`rare`: O(rare rows) for both. A usual insert: no index entry, but the test of a trigger condition,
against one index entry.

## Space complexity

O(rare rows) for the index, against O(rows).

## Trade-offs

- If all you need is the small index, a partial index on the flag itself,
  `WHERE active = 0`, does it without a new column: `database.partial_index`. The marker is worth it
  when the condition is longer than one comparison, when NULL has to be covered, or when the flag is
  to be replaced by the marker step by step.
- Writes that change the flag write the row twice.
- Triggers are easy to overlook. A generated column (SQLite 3.31, PostgreSQL 12) can hold the same
  expression without them.
- When the minority grows to a good part of the table, the advantage is gone.

## Limitations

- The flag is a column with 0, 1 or NULL.
- `key` must be unique; the triggers find the row by it.
- Rows written while triggers are switched off or dropped are not marked. `mismatches()` finds that,
  and `install()` repairs it.
- `install()` rewrites the marked rows and holds the write lock meanwhile.
- Bad names or `usual` raise `ValueError`, errors of the database `sqlite3.Error`; nothing is
  changed then.

## Tests

`tests/database/inverse_marker` runs random inserts, updates, replacements, upserts and deletes on
both designs and compares the selections and the marker after each; covers a wrong marker written by
hand, both usual values, NULL, repair, rollback, and reads the plan.
