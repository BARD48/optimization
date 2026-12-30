# Fold an array inside its row

`database.row_local_aggregation`

## Problem

Each row holds an array, for example the prices of an order's lines as JSON, and a report wants
their sum beside the other columns. The query that comes to mind joins the table with the elements
and groups by the row. That multiplies the rows by the length of the arrays, copies the outer
columns every time, and sorts it all only to put every row together again.

## When to use it

- A value is computed from an array, or from another nested value, of the same row.
- The other columns of the row are wanted as well.

## Approach

The elements of one row are already together. Read and fold them in a scalar subquery that sees
only the current row. No join, no sort, no group.

## Baseline implementation

[baseline.py](baseline.py) uses `LEFT JOIN json_each(...)` and `GROUP BY` all selected columns.

## Optimized implementation

[optimized.py](optimized.py) selects the columns and
`(SELECT sum(value) FROM json_each(table.column))`. `min`, `max`, `avg` and `count` work the same
way.

## Usage

```python
import sqlite3

from velopt.database import sum_in_row

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE purchase (id INTEGER PRIMARY KEY, name TEXT, prices TEXT)")
connection.executemany(
    "INSERT INTO purchase (name, prices) VALUES (?, ?)",
    [("Ada", "[5, 7, 1]"), ("Bo", "[]"), ("Cy", None)],
)
print(sum_in_row(connection, "purchase", ["id", "name"], "prices"))
print(sum_in_row(connection, "purchase", ["name"], "prices", fold="count", where="id < 3"))
connection.close()
```

## Benchmark

```bash
velopt bench database.row_local_aggregation --quick
```

The sum of twenty numbers per row is delivered with a key and two text columns. Some rows have no
array. Both results are sorted before they are compared.

## Time complexity

O(elements). The join has the same number of elements to read, and O(elements × log elements) to
sort them if no index delivers the groups in order.

## Space complexity

O(1) besides the result. The sort keeps every element with a copy of the outer columns, in memory or
in a temporary file.

## Trade-offs

- If the groups come in the order of the table anyway, for instance `GROUP BY` the integer primary
  key alone, SQLite does not sort, and the difference is small.
- To group by something *across* rows (the sum per customer), the join is right.
- If the sum is needed often, store it when the row is written.

## Limitations

- Every row gives one result. The join merges rows whose selected columns are all equal, so the two
  are the same only if a unique column is among them.
- Without elements the fold is `None`, not 0. An inner join would lose those rows altogether.
- Elements that are not numbers count as SQLite sees them: `true` is 1, text without a leading
  number is 0 in a sum.
- Text that is not JSON raises `sqlite3.OperationalError` for the whole query.
- `where` becomes part of the SQL. Write it in the program and pass values as parameters.
- It needs SQLite's JSON functions, which are always built in since version 3.38. In PostgreSQL the
  same query is written with `unnest(...)` or `jsonb_array_elements(...)`.

## Tests

`tests/database/row_local_aggregation` compares both ways for every fold on random arrays with
nulls, floats, empty and missing arrays; checks one row, no rows and damaged JSON; and reads the
plan to see that nothing is sorted.
