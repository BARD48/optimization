# Split an OR across two columns

`database.split_or`

## Problem

"The last twenty messages I sent or received" asks for a value in either of two columns. No single
index is sorted that way. At best the database collects all matches through two indexes, opens each
row, sorts everything and keeps twenty; at worst it reads the table.

## When to use it

- One value is looked for in two columns: sender or receiver, source or target, author or editor.
- The newest few are wanted, and there are many matches.
- Each of the two columns has, or can have, an index that continues with the sort column.

## Approach

Ask two questions and put the answers together. Each question is one equality, so its index can
deliver the matches already sorted. Merging two sorted streams needs no sort and can stop early.

## Baseline implementation

[baseline.py](baseline.py): `WHERE a = ? OR b = ? ORDER BY ... LIMIT ...`.

## Optimized implementation

[optimized.py](optimized.py) joins two `SELECT`s with `UNION ALL`. The second one leaves out rows
that the first has already found, with `a IS NOT ?`, which is also right when `a` is NULL. Plain
`UNION` would have to compare whole rows to remove repeats, and would also merge different rows that
look alike.

## Usage

```python
import sqlite3

from velopt.database import either_column

connection = sqlite3.connect(":memory:")
connection.executescript("""
    CREATE TABLE messages (id INTEGER PRIMARY KEY, sender TEXT, receiver TEXT, sent INTEGER);
    CREATE INDEX messages_sender ON messages (sender, sent, id);
    CREATE INDEX messages_receiver ON messages (receiver, sent, id);
    INSERT INTO messages (sender, receiver, sent) VALUES
        ('ada', 'bo', 1), ('bo', 'ada', 2), ('ada', 'ada', 3), ('bo', 'cy', 4);
""")
rows = either_column(
    connection,
    "messages",
    "sender",
    "receiver",
    "ada",
    key="id",
    order_by="sent",
    columns=["sender", "receiver"],
    limit=2,
)
print(rows)
connection.close()
```

## Benchmark

```bash
velopt bench database.split_or --quick
```

Twenty rows out of many matches. Both variants run on the same database with the same two indexes.
`vm_steps` counts the instructions the database executed.

## Time complexity

O(`limit`) index steps, against O(matches × log matches) for collecting and sorting.

## Space complexity

O(1) beyond the result; the baseline sorts all matches.

## Trade-offs

- **SQLite answers `OR` with two indexes by itself.** So without `limit`, or with indexes on the bare
  columns only, there is little or no gain. The gain comes from the sort column inside the index.
- Without any index this reads the table twice instead of once and is slower.
- Two indexes with the sort column are larger and are maintained by each insert.
- With three or more columns the statement grows and so does the chance of a mistake. A separate
  table of participants, one row per person and message, may then be the better design.

## Limitations

- The order is fixed: `order_by`, then `key`, both from high to low, NULL last.
- `key` must be unique, or the order of equal rows is open.
- `value=None` finds nothing, as `= NULL` does. A list of values is not supported.
- Bad names or a negative limit raise `ValueError`, unknown names `sqlite3.OperationalError`.
- Other databases: PostgreSQL can combine two indexes for the `OR` as well, but also has to sort;
  the same rewrite applies, with `IS DISTINCT FROM` for `IS NOT` and `NULLS LAST` for the order.

## Tests

`tests/database/split_or` compares with the `OR` on random rows with NULLs, ties, rows that match
twice and rows that look alike, for several limits and with and without indexes; reads the plan to
see that nothing is sorted; and checks that the work does not grow with the matches.
