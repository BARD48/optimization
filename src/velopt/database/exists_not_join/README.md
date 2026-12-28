# EXISTS instead of join and DISTINCT

`database.exists_not_join`

## Problem

"Customers that have a paid order" is written as a join, which returns a customer once for each
order. `DISTINCT` is added to repair that. The database reads all orders, builds a row for each,
and compares complete rows, wide columns included, only to throw them away.

## When to use it

- The other table only decides whether a row belongs to the result; none of its columns is shown.
- A parent can have many matching children.

## Approach

Ask the question as it is meant: does a child exist? The database may stop at the first one.

## Baseline implementation

[baseline.py](baseline.py) joins the children and removes the repeats with `DISTINCT`.

## Optimized implementation

[optimized.py](optimized.py) selects from the parents alone, with a correlated `EXISTS`. The result
is sorted by the parents' key and each parent appears once by construction.

## Usage

```python
import sqlite3

from velopt.database import parents_with_child

connection = sqlite3.connect(":memory:")
connection.executescript("""
    CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT);
    CREATE TABLE orders (id INTEGER PRIMARY KEY, customer INTEGER, state TEXT);
    CREATE INDEX orders_customer ON orders (customer, state);
    INSERT INTO customers VALUES (1, 'Ada'), (2, 'Bo'), (3, 'Cy');
    INSERT INTO orders (customer, state) VALUES (1, 'paid'), (1, 'paid'), (2, 'new');
""")
rows = parents_with_child(
    connection,
    "customers",
    "orders",
    key="id",
    foreign_key="customer",
    columns=["name"],
    child_where="state = :state",
    parameters={"state": "paid"},
)
print(rows)
connection.close()
```

## Benchmark

```bash
velopt bench database.exists_not_join --quick
```

Customers with many orders each, with an index on the reference. `vm_steps` counts the instructions
the database executed.

## Time complexity

O(parents) index lookups, against O(children) joined rows and their comparison.

## Space complexity

No intermediate rows. `DISTINCT` keeps a copy of the rows it has seen unless they arrive sorted.

## Trade-offs

- **Without an index that starts with the reference**, SQLite searches the children for each parent.
  Create it: `database.foreign_key_index` finds missing ones.
- With at most one child per parent there are no repeats, and a plain join is as good.
- When only a few of many parents have a child, start from the children instead:
  `database.small_side_first`.

## Limitations

- `child_where` becomes part of the SQL. Write it in the program, pass values in `parameters`. A
  column name unknown to the children is looked up in the parents, so spell names with care.
- A child whose reference is NULL belongs to no parent. An orphan is ignored.
- Bad names raise `ValueError`, unknown tables or columns `sqlite3.OperationalError`.
- Other databases: standard SQL. Their planners often turn `EXISTS` into a semi-join and choose the
  direction themselves; few remove a `DISTINCT` that is written by hand.

## Tests

`tests/database/exists_not_join` compares with the baseline on random data with NULL references,
orphans, repeated names and empty tables, and counts that one child per parent is looked at.
