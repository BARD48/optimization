# Probe by key instead of hashing a table

`database.force_keyed_probe`

## Problem

A query wants the newest twenty rows that pass a check in another table: public, or shared with
somebody. Twenty lookups in an index would do. The planner reads the whole other table into a hash
table first, because it compares the two ways as if every row were going to be checked, and does not
see that the limit ends the query early.

## When to use it

- The query has a small `LIMIT`, an index delivers its order, and rows that pass are not rare.
- The check is an `EXISTS` or `IN` that cannot become a join, typically below an `OR`, or a join.
- You have seen a `hashed SubPlan` or a `Hash` over a large table in its plan.

## Approach

A hash table must fit into the memory of the operation. For this one statement that memory is set to
the smallest value, so hashing a large table is not possible, and hash joins are switched off. What
remains is the lookup by key.

## Baseline implementation

[baseline.py](baseline.py) runs the query as it is.

## Optimized implementation

[optimized.py](optimized.py):

1. `probe_by_key` opens a transaction, or a savepoint, sets `work_mem`, `hash_mem_multiplier` and
   `enable_hashjoin` for it, and runs the query.
2. In a larger transaction it puts the old values back, because settings last until its end.
3. The query is never prepared. A stored plan would ignore the settings, or outlive them.
4. `hashed_relations` plans the query both ways and names the tables that would be hashed. It shows
   whether there is anything to gain, and whether the change works.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import hashed_relations, probe_by_key

QUERY = """
SELECT id FROM doc WHERE id %% 5 = 0 OR EXISTS (SELECT 1 FROM share WHERE share.doc = doc.id)
ORDER BY id LIMIT %s"""

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("CREATE TEMP TABLE doc AS SELECT generate_series(1, 20000) AS id")
    connection.execute("CREATE TEMP TABLE share AS SELECT id AS doc FROM doc WHERE id % 3 = 0")
    connection.execute("CREATE INDEX ON doc (id)")
    connection.execute("CREATE INDEX ON share (doc)")
    connection.execute("ANALYZE doc, share")
    for keyed in (False, True):
        print(keyed, hashed_relations(connection, QUERY, (5,), keyed=keyed))
    print(probe_by_key(connection, QUERY, (5,)))
```

## Benchmark

```bash
velopt bench database.force_keyed_probe --quick
```

The first 20 documents that are public or shared, from tables of growing size. The rows must be
equal. It needs a server and is skipped without one.

## Time complexity

O(rows of the other table) for the hash, however small the limit is. By key it is O(rows checked x
log rows), and with the limit that is a few dozen.

## Space complexity

O(1) instead of a hash table of up to `work_mem x hash_mem_multiplier`.

## Trade-offs

- **It takes a choice away from the planner, and most of the time the planner is right.** Without a
  limit, or when almost no row passes the check, one lookup per row is far slower than one hash
  table. Measure with your data, and again when the data has changed.
- First try to write the query so that the question does not come up: two queries with a limit each,
  joined by `UNION ALL` (`database.split_or`), need no settings.
- The two round trips for the settings weigh on a query that takes less than a millisecond.

## Limitations

- A related table that fits into 64 kB is still hashed. There it does no harm.
- The little memory holds for the whole statement. If it must also sort many rows, it sorts them on
  disk. Give the order an index.
- Needs an index on the column of the check. Without one the lookup reads the table for every row.
- Plans of functions that the query calls may be stored ones and stay as they are.
- `hashed_relations` reads the text of a plan, which differs between versions of the server. It
  knows PostgreSQL 14 and later. It does not name tables that are hashed only to group them.
- A query that writes is committed at the end of the call, or is part of your transaction.

## Tests

`tests/database/force_keyed_probe` compares rows with and without it for random queries, reads both
plans, checks that the settings are back after success, errors, in nested transactions and beside a
value somebody had set, and that no stored plan carries the change on.
