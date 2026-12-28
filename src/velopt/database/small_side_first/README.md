# Start from the small side

`database.small_side_first`

## Problem

"Orders with a complaint" walks through all orders and looks for a complaint of each. There are very
many orders and a handful of complaints, so nearly every lookup finds nothing.

## When to use it

- Few children exist, or few meet the condition, and they belong to few of many parents.
- The parents are wanted by key, not in an order that forces a walk over all of them anyway.

## Approach

The small table names the parents it belongs to. Read its distinct references, then look up those
parents by key.

## Baseline implementation

[baseline.py](baseline.py) tests every parent with `EXISTS`, which is a good way when most parents
have children.

## Optimized implementation

[optimized.py](optimized.py) selects the distinct references of the children in a subquery and joins
the parents to it. `CROSS JOIN` makes SQLite keep this order; it has no other meaning here, since
the join has a condition.

## Usage

```python
import sqlite3

from velopt.database import parents_of_rare_children

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, name TEXT)")
connection.execute("CREATE TABLE complaints (id INTEGER PRIMARY KEY, parent INTEGER, state TEXT)")
connection.executemany("INSERT INTO orders VALUES (?, ?)", [(n, f"order {n}") for n in range(1000)])
connection.execute(
    "INSERT INTO complaints (parent, state) VALUES (7, 'open'), (7, 'new'), (3, 'done')"
)

print(
    parents_of_rare_children(
        connection,
        "orders",
        "complaints",
        key="id",
        foreign_key="parent",
        columns=["name"],
        child_where="state <> :state",
        parameters={"state": "done"},
    )
)
connection.close()
```

## Benchmark

```bash
velopt bench database.small_side_first --quick
```

Sixty complaints and a growing number of orders. `vm_steps` counts the instructions the database
executed.

## Time complexity

O(children + matching parents × log parents), against O(parents × log children).

## Space complexity

O(distinct references) for removing repeats and sorting.

## Trade-offs

- **No gain when children are spread over many parents.** Then all children are read and their
  references are made distinct and sorted, which costs more than asking each parent once. Use
  `database.exists_not_join` for that case. The example shows both sides.
- If `child_where` is selective but has no index, the whole child table is read. That is fine for a
  small table and not for a large one: add a partial index, `database.partial_index`.
- The best side can change as the data grows. A planner with fresh statistics (`ANALYZE`) may choose
  by itself; this function fixes the choice.

## Limitations

- `key` must be unique in the parents; otherwise it is not clear what "each once" means.
- NULL references and orphans are ignored.
- `child_where` becomes part of the SQL; pass values in `parameters`. Bad names raise `ValueError`,
  unknown ones `sqlite3.OperationalError`.
- Other databases: write `JOIN` or `key IN (SELECT ...)`. Their planners choose the order from
  statistics, which are worth checking first when the plan is bad.

## Tests

`tests/database/small_side_first` compares with the baseline on random data with NULLs, orphans and
empty tables; reads the plan; and counts work for rare children, where it does not grow with the
parents, and for spread children, where the baseline does less.
