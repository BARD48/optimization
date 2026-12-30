# A cheap condition beside the costly one

`database.implied_condition`

## Problem

`WHERE distance(lat, lon, ?, ?) <= 10` hides the condition inside a function. The database cannot
look into it, so it calls the function for every row, and no index is used. The same happens with
`lower(name) LIKE ...`, similarity scores, date arithmetic on a column, or access functions.

## When to use it

- A costly function decides about rows, and something simple follows from its being true: a range, a
  prefix, a length, a tenant.
- The simple thing is a comparison of a bare column with an index.

## Approach

Write the simple condition beside the exact one. It may accept too many rows but must never reject a
row the exact one accepts. The index finds the candidates; the function decides about those.

## Baseline implementation

[baseline.py](baseline.py) uses the exact condition alone.

## Optimized implementation

[optimized.py](optimized.py) has two functions:

- `with_implied` selects with both conditions.
- `check_implied` searches the table for a row that meets the exact condition but not the implied
  one, for each given set of parameters, and raises `NotImplied` with the row. A missing row makes no
  noise in production, so this belongs in a test.

## Usage

```python
import sqlite3

from velopt.database import check_implied, with_implied

connection = sqlite3.connect(":memory:")
connection.create_function("days_between", 2, lambda a, b: abs(a - b), deterministic=True)
connection.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, day INTEGER)")
connection.execute("CREATE INDEX visits_day ON visits (day)")
connection.executemany("INSERT INTO visits (day) VALUES (?)", [(n,) for n in range(1000)])

exact = "days_between(day, :today) <= :days"
implied = "day BETWEEN :today - :days AND :today + :days"
print(
    with_implied(
        connection,
        "visits",
        ["id", "day"],
        exact=exact,
        implied=implied,
        order_by="id",
        parameters={"today": 500, "days": 1},
    )
)
samples = [{"today": 0, "days": 3}, {"today": 999, "days": 0}]
print(check_implied(connection, "visits", exact=exact, implied=implied, samples=samples))
connection.close()
```

## Benchmark

```bash
velopt bench database.implied_condition --quick
```

Places within ten kilometres of a point, with a distance function in Python. `function_calls` counts
its calls.

## Time complexity

O(log rows + candidates × cost of the function), against O(rows × cost of the function).

## Space complexity

The index on the bare column.

## Trade-offs

- If the implied condition lets most rows through, it adds a test and an index walk and saves
  nothing. Choose the narrowest one that is surely implied.
- Without an index it still helps when the function is costly: the cheap test runs first.
- If the condition is a pure function of the row, an index on the expression, such as
  `CREATE INDEX ... ON people (lower(name))`, may be simpler. It does not work when the function also
  depends on the question, as a distance does.
- There are now two conditions to maintain. When the function changes, the check must run again.

## Limitations

- **A wrong implied condition loses rows silently.** `check_implied` tests the rows and parameters it
  is given; it is evidence, not a proof. Leave some room for rounding at the borders.
- The order in which SQLite evaluates the two conditions without an index is not promised.
- Conditions become part of the SQL; pass values in `parameters`.
- `NotImplied` and bad names are `ValueError`s, errors of the database `sqlite3.Error`. The database
  hides an error raised in a Python function behind "user-defined function raised exception".
- Other databases: the same everywhere. PostgreSQL may look through simple SQL functions by itself,
  but not through others.

## Tests

`tests/database/implied_condition` compares the rows with the function alone for many places and
distances, counts function calls with and without an index, and gives the check wrong, NULL and
borderline conditions.
