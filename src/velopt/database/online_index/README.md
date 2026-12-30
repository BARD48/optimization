# Build an index while the table is used

`database.online_index`

## Problem

Programs create their indexes at the start with `CREATE INDEX IF NOT EXISTS`. On a large table this
keeps every writer out for minutes. `CONCURRENTLY` avoids that and brings its own traps: several
processes start at the same time and build together, a failed build leaves an invalid index that
slows writes and serves nobody, and `IF NOT EXISTS` is content with it. The same clause also accepts
an old index when the definition in the program has changed.

## When to use it

- The table is written to while the index is built.
- Several copies of a program start at the same time and all want the index.
- Index definitions live in the program and change now and then.

## Approach

Look before you build. The catalog says whether an index of that name exists, whether it is valid,
and what it is. Only if something is missing, take a lock that marks the one builder, build with
`CONCURRENTLY`, and for a changed definition build the new index beside the old one, swap the names,
and drop the old one.

## Baseline implementation

[baseline.py](baseline.py) runs `CREATE INDEX IF NOT EXISTS`.

## Optimized implementation

[optimized.py](optimized.py), `ensure_index(connection, table, name, definition)`, answers with one
word: `present`, `built`, `rebuilt`, `replaced` or `busy`.

- To compare definitions it creates the wanted index on an empty temporary copy of the table and
  reads how the server writes it. Another spelling is therefore no difference.
- One builder at a time, by an advisory lock that is only tried. Waiting for it could block forever:
  a concurrent build waits for other sessions, also for those that wait for the build.
- A build that fails is removed before the error is raised. What a crash left behind (`name__new`,
  `name__old`, an invalid index) is removed by the next call.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import ensure_index

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("CREATE TEMP TABLE item (id bigint, title text)")
    print(ensure_index(connection, "item", "item_title", "(lower(title))"))  # built
    print(ensure_index(connection, "item", "item_title", "(lower(title))"))  # present
    print(ensure_index(connection, "item", "item_title", "(lower(title), id)"))  # replaced
```

Run the example with `velopt demo database.online_index`.

## Benchmark

```bash
velopt bench database.online_index --quick
```

An index is built while another connection inserts rows without a break. The index and the rows must
be the same in the end. `longest_write_ms` is the longest time one insert took. It needs a server
and is skipped without one.

## Time complexity

O(1) statements when the index is there. A build reads the table twice, where the usual one reads it
once.

## Space complexity

While a definition is replaced, both indexes exist and need disk space.

## Trade-offs

- An online build takes longer and costs more work. On a new or empty table, or during a planned
  stop, plain `CREATE INDEX` is better.
- It must wait for every transaction that was open when it began. A forgotten transaction keeps it
  waiting; see `database.idle_transaction_limit`.
- The look at the start costs a few statements, and a temporary table when the index exists.

## Limitations

- `definition` is SQL text and must come from the program.
- It needs autocommit mode, so it cannot be part of a migration that is one transaction. A direct
  connection is needed as well: the lock belongs to the session.
- `busy` means that somebody else is building. The caller decides whether to go on without the
  index.
- Indexes of constraints (`PRIMARY KEY`, `UNIQUE`) are recognised, but never changed. Partitioned
  tables cannot be indexed concurrently; the server's error is raised.
- A `statement_timeout` of the session also limits the build.
- The tablespace is not compared. Index names have at most 58 bytes, to leave room for the suffix.

## Tests

`tests/database/online_index` holds a transaction open to stop a build in the middle: writers go on,
a second caller returns at once, and the old index still serves while a new one is built. It also
covers five callers together, invalid indexes, failed builds, leftovers of a crash, constraints and
odd names.
