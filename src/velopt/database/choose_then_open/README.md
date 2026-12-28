# Choose the rows, then open them

`database.choose_then_open`

## Problem

"The twenty newest messages with their bodies" is often written as one join with `ORDER BY` and
`LIMIT`. The database then looks up the details of every candidate and sorts all of them, and
throws nearly everything away.

## When to use it

- A small number of rows is wanted from many candidates.
- What decides the order is narrow; what is shown is wide, or sits in another table.
- No index delivers the rows in the wanted order already.

## Approach

First find the keys of the winners from the narrow columns, with every filter applied. Then join and
read the wide columns for those keys.

## Baseline implementation

[baseline.py](baseline.py) joins, filters, sorts and cuts in one step.

## Optimized implementation

[optimized.py](optimized.py) puts the choice in a common table expression that returns the keys and
the sort value, and joins the tables to it by key. Two points keep the result the same:

- The key is part of the sort, so rows with equal values have a fixed order.
- An inner join also filters. With `required=True` that filter moves in front of the cut, as
  `EXISTS`; otherwise the result could be shorter than `limit`.

## Usage

```python
import sqlite3

from velopt.database import newest_with_details

connection = sqlite3.connect(":memory:")
connection.executescript("""
    CREATE TABLE messages (id INTEGER PRIMARY KEY, sent INTEGER, subject TEXT);
    CREATE TABLE bodies (message INTEGER PRIMARY KEY, body TEXT);
    INSERT INTO messages VALUES (1, 10, 'old'), (2, 30, 'new'), (3, 30, 'also new'), (4, 20, 'x');
    INSERT INTO bodies VALUES (1, 'a'), (3, 'c');
""")
rows = newest_with_details(
    connection,
    "messages",
    "bodies",
    key="id",
    item_key="message",
    order_by="sent",
    columns=["id", "subject"],
    detail_columns=["body"],
    limit=2,
    where="id <> :hidden",
    parameters={"hidden": 4},
)
print(rows)
connection.close()
```

## Benchmark

```bash
velopt bench database.choose_then_open --quick
```

Twenty messages out of many, filtered by state. `vm_steps` counts the instructions the database
executed.

## Time complexity

O(candidates) to choose, then `limit` lookups in each table. The baseline adds one lookup in the
details for each candidate.

## Space complexity

O(`limit`) narrow rows while choosing.

## Trade-offs

- If an index delivers the rows in the wanted order, the database stops after `limit` rows by
  itself. Then the plain join is as fast, or a little faster.
- With `required=True` the choice looks into the details table for each candidate; what is saved is
  only the reading of wide columns. Benefit is smaller, and with short details there may be none.
- When most candidates are wanted, the extra step costs more than it saves.

## Limitations

- An item must have at most one row in the details table. With several, the result has more rows than
  `limit`; collect such children with `database.parent_once`.
- `where` is over `items` only and becomes part of the SQL: write it in the program and pass values
  through `parameters`. The parameter name `velopt_limit` is taken.
- NULL sorts last here, as SQLite does for `DESC`. PostgreSQL puts NULL first unless told
  `NULLS LAST`; add it when you carry the statement over.
- `CROSS JOIN` makes SQLite keep the written order. Elsewhere write `JOIN`; the planner decides.
- Bad names raise `ValueError`, unknown ones `sqlite3.OperationalError`.

## Tests

`tests/database/choose_then_open` compares with the baseline on random rows with many ties, NULLs
and missing details, for several limits, with and without filters and `required`; checks that a full
result is returned when rows without details are left out, and counts the detail lookups.
