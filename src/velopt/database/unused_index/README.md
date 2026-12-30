# Drop indexes that nobody uses

`database.unused_index`

## Problem

Indexes are added for a query and stay when the query is gone. Each one is written with every insert
and with most updates, is vacuumed, takes disk space and memory. Nobody dares to drop one, because a
wrong guess is noticed by everybody at once.

## When to use it

- A table with many indexes is written often.
- The usual load of all seasons fits in the time you are ready to watch: a report of the month needs
  more than a month.

## Approach

Two looks at the server's counters with a stated time between them. An index is called unused if its
counter did not move, if it existed at the first look, and if no counter was reset in between.
Before one is dropped, the statements that bring it back are handed to you.

## Baseline implementation

[baseline.py](baseline.py) is the query that is passed around: `idx_scan = 0`. It knows neither
since when the counters run nor what an index is there for. The more careful usual way is to keep
all.

## Optimized implementation

[optimized.py](optimized.py):

1. `read_usage` stores the counters, the time, and when the counters were last reset. The result
   consists of plain values and can be kept as JSON.
2. `find_unused` compares, after `shortest_window` at the earliest. It leaves out unique indexes and
   those of constraints, of a replica identity, of `CLUSTER` and of extensions, and invalid ones.
   Parts of a partitioned index count for the whole. New indexes are listed as unknown.
3. An index that starts with the columns of a foreign key is marked. Deleting in the parent table
   needs it, and that may be rare.
4. `drop_with_restore` returns what it would do. It acts only when it is given a function `keep`,
   which first receives the script for the way back. It looks at the counter once more, and drops
   `CONCURRENTLY`.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import json
import os
from dataclasses import asdict
from datetime import timedelta

import psycopg

from velopt.database import IndexUsage, NoVerdict, drop_with_restore, find_unused, read_usage

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    stored = json.dumps(asdict(read_usage(connection)))

    # some weeks later
    try:
        found = find_unused(
            connection, IndexUsage(**json.loads(stored)), shortest_window=timedelta(days=30)
        )
    except NoVerdict as error:
        print(error)
    else:
        for index in found.unused:
            print(index.bytes, index.foreign_key, drop_with_restore(connection, index))
            # drop_with_restore(connection, index, keep=file.write) does it
```

## Benchmark

```bash
velopt bench database.unused_index --quick
```

Rows are inserted into a table with a primary key and five unused indexes, and into the same table
after the five were found and dropped. It needs a server and is skipped without one.

## Time complexity

An insert costs O(indexes x log rows). Finding costs two queries over the catalog.

## Space complexity

The pages of the dropped indexes are given back. The stored counters take one number per index.

## Trade-offs

- **The way back is slow.** Creating a large index again takes as long as it did the first time, and
  the queries that needed it are slow until then. Drop one, watch, then the next.
- Fewer indexes also mean more updates that touch no index at all, which the server does cheaper.
- An index that is used, but for which another would do as well, is not found here.

## Limitations

- **Only the server that is asked is judged.** Queries on a standby count there. The numbers (`oid`)
  of indexes are the same on a physical standby: look on each server, and drop what is unused on
  all.
- The planner uses statistics of an index on an expression even if it never reads the index. After
  such a drop, estimates can get worse.
- `CREATE INDEX` and `DROP INDEX CONCURRENTLY` from the script must be sent one by one, not as one
  text; `psql -f` does that.
- For a partitioned index the drop needs a short lock on the whole table, and the way back holds up
  writers. The parts get new names.
- Scans of partitions that were dropped in the meantime are not seen.
- A scan is counted some moments after it happened, and in a transaction only at its end.
- `NoVerdict` and `StillUsed` (both `RuntimeError`), `ValueError` in a transaction,
  `psycopg.errors.LockNotAvailable` when the lock on a partitioned table was not free.

## Tests

`tests/database/unused_index` checks one index of every kind that must stay, a use between finding
and dropping, resets, windows that are too short, partitions, foreign keys, the script against the
original for unusual indexes, other writers during the drop, and a drop that is broken off.
