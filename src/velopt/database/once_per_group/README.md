# Once per parent, not once per child

`database.once_per_group`

## Problem

A query calls a helper function for every row: may this user read the folder, what is the label of
the category, which tax rule applies to the country. The answer depends on the parent only, and many
rows share a parent, so nearly every call repeats an earlier one.

## When to use it

- The function is costly: written in a slow language, or a query of its own.
- Its argument has few different values among many rows.

## Approach

Collect the distinct parents, call the function once for each, and join the answers to the rows.

## Baseline implementation

[baseline.py](baseline.py) has the function in the select list.

## Optimized implementation

[optimized.py](optimized.py) builds two common table expressions: the chosen rows, and one answer
for each distinct parent. The second is marked `MATERIALIZED`, so that the database computes it once
and does not merge it back into the main query. The join uses `IS`, which treats NULL as a value, so
rows without a parent get the function's answer for NULL.

## Usage

```python
import sqlite3

from velopt.database import per_group_function

connection = sqlite3.connect(":memory:")
calls = []
connection.create_function("label", 1, lambda folder: calls.append(folder) or f"folder {folder}")
connection.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, folder INTEGER)")
connection.executemany("INSERT INTO documents (folder) VALUES (?)", [(n % 2,) for n in range(6)])
print(per_group_function(connection, "documents", key="id", group="folder", function="label"))
print(len(calls), "calls")
connection.close()
```

## Benchmark

```bash
velopt bench database.once_per_group --quick
```

Forty documents in each folder and a function that costs some tens of microseconds.
`function_calls` counts its calls.

## Time complexity

O(rows × log parents + parents × cost of the function), against O(rows × cost of the function).

## Space complexity

O(distinct parents) for the answers.

## Trade-offs

- For a cheap function, such as `lower()`, the extra steps cost more than the calls they save.
- When nearly every row has a parent of its own, nothing is saved.
- If the function is itself a query on the parent, a plain join to the parent table is better still.
- An answer that rarely changes can be stored with the parent.

## Limitations

- The function must depend on its argument alone. If it reads a clock or a counter, or writes, the
  result differs from the baseline.
- One argument. Combine several into one, or write the query by hand in the same form.
- An error in a Python function appears as `sqlite3.OperationalError` without its own message.
- `where` becomes part of the SQL; pass values in `parameters`. Bad names raise `ValueError`.
- `MATERIALIZED` is used from SQLite 3.35 on; the join relies on SQLite's automatic index for the
  answers, which is on by default.
- Other databases: PostgreSQL knows `MATERIALIZED` since version 12; write
  `IS NOT DISTINCT FROM` for `IS`, or handle NULL apart, because that comparison cannot be hashed.

## Tests

`tests/database/once_per_group` compares with one call per row for random parents, NULL, filters and
empty tables, and counts the calls: exactly one for each distinct parent that is selected.
