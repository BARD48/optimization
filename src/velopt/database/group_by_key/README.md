# Group by the key alone

`database.group_by_key`

## Problem

A query shows documents with the number and size of their parts. Everything it selects, the long
texts too, is listed in `GROUP BY`. The server carries these columns through the join for every
part and hashes or sorts them to find the groups.

## When to use it

- Child rows are folded and wide columns of the parent are shown beside the result.
- The key that identifies the parent is short.
- The server cannot know that the columns follow from the key, or the joined rows are wide.

## Approach

Group the children by their reference alone, then join the parent by its key. A parent without
children gets the stated value for empty.

PostgreSQL narrows the grouping by itself in some cases. Which form runs with a narrow key:

| Written as | When it holds |
| --- | --- |
| `GROUP BY p.id`, other columns selected | only if `p.id` is the whole primary key of a base table, not deferrable; refused for a view or a table without it |
| `GROUP BY` all columns | narrowed by the server when they include that primary key, or from version 18 the columns of a unique index that are all `NOT NULL`; also through a view or subquery that is merged, and on the outer side of a join |
| `GROUP BY` all columns, no such proof | every column stays in the key: no declared key, a unique column that may be NULL, a subquery that is not merged (`OFFSET`, `DISTINCT`, its own `GROUP BY`) |
| `min(p.title)`, `any_value(p.title)` with `GROUP BY p.id` | always narrow; equal only if the column has one value per key; `any_value` from version 16, `min` not for every type |
| children first, then join | always narrow, and the wide columns are read once per parent |

`database.row_local_aggregation` folds an array inside one row, and `database.parent_once` sends a
parent once for many children; neither groups child rows of another table.

## Baseline implementation

[baseline.py](baseline.py) joins and groups by every selected column of the parent.

## Optimized implementation

[optimized.py](optimized.py), `aggregated_query`, groups the child table in a subquery and joins the
result to the parent; `aggregated_rows` runs it. A condition on the parent is repeated inside the
subquery, so that the children of other parents are not added up.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import aggregated_rows

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute("CREATE TEMP TABLE doc (id int, body text)")
    connection.execute("CREATE TEMP TABLE part (doc int, bytes int)")
    connection.execute("INSERT INTO doc VALUES (1, 'long'), (2, 'empty')")
    connection.execute("INSERT INTO part VALUES (1, 10), (1, 20)")
    print(
        aggregated_rows(
            connection,
            "doc",
            "part",
            key="id",
            child_key="doc",
            columns=["id", "body"],
            aggregates={"parts": ("count(*)", "0"), "bytes": ("sum(c.bytes)", "0")},
        )
    )
```

## Benchmark

```bash
velopt bench database.group_by_key --quick
```

Documents with a text of some kilobytes and ten parts each. The rows must be equal;
`grouping_key_columns` is read from the plan. In the data set `declared key` the primary key is
declared, and the server narrows the baseline's grouping itself. It needs a server and is skipped
without one.

## Time complexity

For `n` children of `m` parents: the grouping compares short keys, O(n), instead of O(n) rows with
wide keys.

## Space complexity

O(m) groups of a key and the folded values, instead of O(m) groups holding every column.

## Trade-offs

- Declaring the primary key is better than rewriting, where the table allows it: the server then
  narrows the grouping, and the key is checked. The wide columns are still carried through the join.
- With a condition on the parent the condition runs twice. An expensive one is better stored first.
- When few parents are chosen and the children have an index on their reference, a lateral subquery
  that folds the children of one parent at a time can read less.
- With short columns there is nothing to gain.

## Limitations

- `key` must be unique and not NULL in the parent. Where it is not, the results differ: the baseline
  merges equal rows.
- Aggregates are over the children alone. In the baseline a parent without children still has one
  joined row, so `count(*)` counts 1 there and 0 here; `array_agg` gives `{NULL}` there.
- Sums of floating point numbers and `array_agg` without `ORDER BY` depend on the order of the rows,
  which may differ between the two forms.
- One parent table, one child table, one key column. Names are checked; the expressions and `where`
  are SQL written in the program.

## Tests

`tests/database/group_by_key` compares with the baseline on random rows with NULLs, parents without
children, orphans, equal texts under different keys and with conditions, and reads the plans of the
server for the cases of the table above.
