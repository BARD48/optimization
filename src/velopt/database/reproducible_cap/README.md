# A limit with one answer

`database.reproducible_cap`

## Problem

`ORDER BY score DESC LIMIT 50` looks exact, but when several rows share the fiftieth score, the
query does not say which of them it wants. The database takes the ones it meets first. An index that
is added or dropped, new statistics or an upgrade changes the plan, and with it the answer: a report
differs between two runs, a test fails now and then, a sample cannot be repeated.

## When to use it

- A capped result is compared, cached, repeated or explained to somebody.
- The order has ties, or there is no order at all.
- Pages are cut from the same order; an ambiguous order repeats rows on one page and loses others.

## Approach

Add a unique key as the last column of the order. Every two rows then have a definite order, and a
limit has exactly one answer.

## Baseline implementation

[baseline.py](baseline.py) sorts by the given columns and applies the limit.

## Optimized implementation

[optimized.py](optimized.py):

1. Looks up the primary key, or another unique key over columns that cannot be NULL. If there is
   none it refuses, because no order over that table would be total.
2. Adds the key's columns to the order, unless they are part of it already. They take the direction
   of the last column, so an index on `(team, score)` can still be walked in one direction.

## Usage

```python
import sqlite3

from velopt.database import stable_limit

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE player (id INTEGER PRIMARY KEY, team TEXT, score INTEGER)")
connection.executemany(
    "INSERT INTO player (team, score) VALUES (?, ?)", [("red", n % 3) for n in range(30)]
)
best = stable_limit(
    connection, "player", 4, order=["-score"], where="team = ?", parameters=("red",)
)
print(best)
connection.close()
```

## Benchmark

```bash
velopt bench database.reproducible_cap --quick
```

Three copies of the same rows, with different indexes, are asked the same question. The scores must
be equal in all answers. `different_answers` counts the sets of rows that came back: anything above
one means that the answer depended on the plan. Time is not the point.

## Time complexity

As the order itself: with an index that delivers it, O(limit), otherwise O(n log limit). The extra
column adds comparisons only between rows that are equal in the other columns.

## Space complexity

O(limit) for the sort.

## Trade-offs

- **A limit without any order gets slower.** It could stop at the first rows; now there is a sort,
  or an index is needed. That is the price of a definite answer. If any rows will do, leave it out.
- An index on the order alone may deliver rows by it, while ties have to be sorted by the key. An
  index that ends with the key avoids this. In SQLite every index ends with the row's own number.
- Many rows with the same value at the cut make the choice stable, not meaningful: the lowest key
  wins each time. For a fair choice, order by a hash of the key instead.

## Limitations

- The rows are the same as long as the data is. New rows may still enter the answer.
- Where a total order costs too much and the cap stays without one, rows can change from call to
  call although nothing was written. In PostgreSQL a sequential scan of a large table may start
  where another scan is (`synchronize_seqscans`), parallel workers deliver in any order, and a
  generic plan may replace the plan for the values. Pinning these for the one statement
  (`synchronize_seqscans = off`, `max_parallel_workers_per_gather = 0`,
  `plan_cache_mode = force_custom_plan`, see `database.statement_setting`) makes it repeatable while
  the table is unchanged. That is weaker than an order: a write, new statistics or a new index may
  change the answer.
- SQLite allows NULL in a primary key that is not `INTEGER PRIMARY KEY`, unless the table is
  `WITHOUT ROWID` or the column `NOT NULL`. Such a key is not used, and without another one
  `NoUniqueKey` (a `ValueError`) is raised. The hidden `rowid` is not used either: `VACUUM` may
  renumber it.
- A text key must be unique under the collation of its column, which it is unless the key was
  declared with another one.
- `where` becomes part of the SQL. Write it in the program and pass values as parameters.
- One table only. In a join, end the order with a unique key of each table that can repeat.
- The catalog is read at every call; for a hot query keep the finished SQL.

## Tests

`tests/database/reproducible_cap` asks the same question with different indexes, with a full scan
forced, after unrelated rows were added and removed, and with the rows stored in another order, and
expects one answer where the plain limit gives several. It checks every kind of key, and refuses
tables without a usable one.
