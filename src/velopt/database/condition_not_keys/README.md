# Pass the condition, not the keys

`database.condition_not_keys`

## Problem

One part of a program works out which items a caller may use, writes them out as a list of keys and
hands it to the part that searches. Every request reads and transfers the whole list, and a list
that is cut at a cap silently loses items.

## When to use it

- The rights can be said as a condition on the searched rows: a set of spaces, tenants or groups,
  plus a few exceptions.
- The searched table is in the same database, or can carry the scope of each row.
- A caller may see many items.

Take `database.membership_probe` instead when the rights are one row per caller and item and you
already have a short ranked list; take `indexing.exclusion_filter` when you must keep sending a list
and only want the shorter one.

## Approach

Describe the rights once, as values. Send the values to the search and let the database test them
beside the data, using an index that starts with the scope column.

## Baseline implementation

[baseline.py](baseline.py) reads every allowed key, cuts the list at a cap and searches among them.

## Optimized implementation

[optimized.py](optimized.py): `AccessCondition` holds `scopes`, `excluded` keys and the names of
`rules` that SQL cannot express.

- `clause(style)` gives a SQL condition for `"sqlite"` or `"postgresql"` with at most two bound
  parameters, however long the sets are.
- `select(...)` runs one statement; rules run in Python on the rows the SQL lets through.
- `as_dict()` and `from_dict()` carry the condition to another part; nothing is assumed for a
  missing field.
- No scopes selects nothing.

`check_parity` compares the selected keys with the old expansion before you remove it.

## Usage

```python
import sqlite3

from velopt.database import AccessCondition

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE doc (id INTEGER PRIMARY KEY, scope TEXT, title TEXT)")
connection.executemany(
    "INSERT INTO doc (scope, title) VALUES (?, ?)",
    [("sales", "plan"), ("legal", "contract"), ("sales", "draft"), ("hr", "salaries")],
)
connection.execute("CREATE INDEX doc_scope ON doc (scope, id)")

condition = AccessCondition(
    frozenset({"sales", "legal"}), excluded=frozenset({3}), rules=("published",)
)
published = lambda row: row["title"] != "draft"
print(
    condition.select(
        connection, "doc", ["id", "title"], order_by="id", rules={"published": published}
    )
)
connection.close()
```

## Benchmark

```bash
velopt bench database.condition_not_keys --quick
```

Ten hits for a reader of six of eight spaces. The cap is set out of reach so that both give the same
rows. `values_moved` counts what is handed from the rights part to the search.

## Time complexity

The baseline is O(allowed items) for every request. With an index on scope and order column the
condition is O(rows looked at), but a list of several scopes usually makes the database collect and
sort the matching rows before the limit, so the work inside the database can still grow with them.
What no longer grows is the transfer.

## Space complexity

O(scopes + excluded) on the way between the parts, instead of O(allowed items).

## Trade-offs

- With very few allowed items a key list is small and as fast, or faster.
- The scope of a row must be stored with it, and kept up to date there.
- A rule that runs in Python defeats the database's `LIMIT`: many rows may be read to find a few.
- A long list of excluded keys is the old problem again. Make it a scope or a column instead.
- With many scopes and `ORDER BY` some index on the order column, walked until enough rows pass,
  can be better. Read the plan on your data.

## Limitations

- Values are `int` or `str`; on PostgreSQL one set holds one type. NULL scopes are never allowed.
- Table and column names must be plain names; everything else is a bound parameter.
- `select` is one statement; for one fixed view across several calls use a transaction.
- The condition object is immutable and thread-safe; the connection follows its driver's rules.
- `ValueError` for bad values, names, limits, a missing rule or an unknown field.

## Tests

`tests/database/condition_not_keys` compares the condition with a full expansion on many random
tables, on SQLite and PostgreSQL; covers empty scopes, NULL, rules, limits, hostile values, the
wire form and the index in the query plan.
