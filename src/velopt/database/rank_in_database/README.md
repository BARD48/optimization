# Rank inside the database

`database.rank_in_database`

## Problem

"The three best passages of each document" is often computed by fetching all passages, texts
included, and sorting them in the program. Nearly all of what was read, copied and turned into
objects is then dropped.

## When to use it

- The best, latest or largest few rows are wanted for each of many groups.
- Groups have many more rows than are wanted, or the rows are wide.

## Approach

Ranking needs three narrow values: group, score, key. Let a window function number the rows within
their group, keep the first few numbers, and only then read the wide columns.

## Baseline implementation

[baseline.py](baseline.py) fetches all candidates and groups, sorts and cuts them in Python.

## Optimized implementation

[optimized.py](optimized.py) uses `row_number() OVER (PARTITION BY group ORDER BY score DESC, key)`
in a common table expression that carries keys only, and joins the table to the winners. The key as
last sort column makes the choice between equal rows a fixed one. Groups that are asked for but have
no rows are in the result with an empty list.

## Usage

```python
import sqlite3

from velopt.database import top_per_group

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, player TEXT, points INTEGER)")
connection.execute("CREATE INDEX games_rank ON games (player, points DESC, id)")
connection.execute("INSERT INTO games (player, points) VALUES ('ada', 1), ('ada', 9), ('bo', 4)")
print(
    top_per_group(
        connection,
        "games",
        group="player",
        order_by="points",
        key="id",
        columns=["points"],
        limit=1,
        groups=["ada", "bo", "cy"],
    )
)
connection.close()
```

## Benchmark

```bash
velopt bench database.rank_in_database --quick
```

The three best of fifty passages for each document, with an index that has the order. Look at the
time and at the Python peak.

## Time complexity

O(rows) to number them in index order, or O(rows × log rows) without an index, on narrow values;
then `limit` lookups for each group.

## Space complexity

O(groups × `limit`) in Python, against O(all rows).

## Trade-offs

- If groups are hardly larger than `limit`, all rows are winners and the ranking is extra work.
- The window function still visits every row of the index. With few groups and very large ones, a
  query with `LIMIT` for each group reads less.
- Without the index the database sorts. That still beats sending all rows, but not by as much.
- If the program needs all rows anyway, for another purpose, rank them there.

## Limitations

- `key` must be unique in the table.
- Ties at the border are cut by the key. To keep all equal rows, use `rank()` instead.
- If the database and the program break ties differently (another collation, scores computed in two
  places), do not let both cut. Let the database return every row within a small margin of the k-th
  score and make the final cut in the program.
- `groups` are bound as parameters: no more than the connection allows, 32,766 by default in current
  SQLite versions. They are matched as Python values: `"1"` does not find the group `1`.
- Window functions need SQLite 3.25.
- Bad names raise `ValueError`, unknown ones `sqlite3.OperationalError`.
- Other databases: the statement is standard SQL; write `JOIN` for `CROSS JOIN`. PostgreSQL sorts
  NULL first for `DESC` unless told `NULLS LAST`; it also has `LATERAL` for a limit per group.

## Tests

`tests/database/rank_in_database` compares with the sort in Python on random rows with ties, NULL
scores and a NULL group, for limits below, at and above the group size; covers groups without rows;
and counts that wide values are opened for winners only.
