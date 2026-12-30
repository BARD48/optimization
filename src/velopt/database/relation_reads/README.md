# Reads per table and index

`database.relation_reads`

## Problem

"The indexes that matter fit into memory" is an assumption on which many decisions rest: how large
the server is, whether a table is split, which index is worth its space. The number that is looked
at is the hit ratio of the whole database. It is 99 % on nearly every server, because small, busy
tables fill it with hits, and it says nothing about the one large index that is read again and
again.

## When to use it

- Before buying memory, and after changing its size, to see what became better.
- A query is quick when repeated and slow in between.

## Approach

The server counts, for each table and each index, how many pages it found in its memory and how many
it had to read. Two looks with some time between give the numbers of that time. Divided by the size
of the relation they say how many times over it was read.

## Baseline implementation

[baseline.py](baseline.py) is one ratio from `pg_stat_database`, since the last reset.

## Optimized implementation

[optimized.py](optimized.py):

1. `read_counters` stores the counters and sizes of all relations, with the time, as plain values.
2. `read_shares` looks again and subtracts. `times_read` is the comparable number.
3. New relations, and all of them after a reset of the counters, are listed as `unknown` and not
   guessed. Dropped ones are listed as `gone`.
4. The hidden table for long values, and its index, appear under the name of the table they serve.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os
import time

import psycopg

from velopt.database import read_counters, read_shares

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    first = read_counters(connection)
    time.sleep(0.1)  # in real use an hour of normal load
    report = read_shares(connection, first)
    print(f"{report.seconds:.1f} s, {len(report.unknown)} unknown")
    for one in report.relations[:10]:
        print(f"{one.name} ({one.kind}): {one.times_read:.1f} times, {one.from_memory:.0%} memory")
```

## Benchmark

```bash
velopt bench database.relation_reads --quick
```

Twenty queries hit a small table and one reads a table that is not in memory. `relations_named` is
how many tables the diagnosis points at. The time is not the point. It needs a server and is skipped
without one.

## Time complexity

Two queries over the catalog and the counters, O(tables + indexes) each.

## Space complexity

One row of six values per table and index.

## Trade-offs

- It needs two looks and time between them; the ratio is there at once.
- `EXPLAIN (ANALYZE, BUFFERS)` shows the same for a single query, and is better when you already
  know which one is slow.
- The extensions `pg_stat_statements` and `pg_buffercache` tell which statements read, and what is
  in memory now. This works where no extension can be installed.

## Limitations

- **"Read" means: not in the memory of the server.** The operating system may have had the page and
  given it back without touching the disk. The difference shows in `track_io_timing`.
- A table that is read from start to end on purpose, by a report or a backup, reads its whole size
  and needs no memory for it. The server keeps such scans of large tables out of its memory anyway.
- Counts of a session arrive with a delay of about a second, those of an open transaction at its
  end.
- Partitions are listed one by one.
- `pg_relation_size` is asked for every relation, which touches the file system. Do not run it every
  second on a database with a hundred thousand tables.
- If counters are reset and grow beyond the old value before the second look, the time of the reset
  still shows it: everything is `unknown`.

## Tests

`tests/database/relation_reads` reads a table and an index exactly once from below, checks the
multiple, the second time from memory, long values, new, dropped, emptied and reset relations, and
that counters can be stored as JSON.
