# A cleaning rhythm for one table

`database.per_table_maintenance`

**An experiment, not a recommendation.** It is safe. It only pays if a comparison with a freshly
built table shows it, and often that comparison shows little.

## Problem

An update leaves the old version of the row behind, and the server cleans a table when a fifth of
its rows are dead. In a table with a hundred million rows that is twenty million, and they stay for
days. The table and its indexes grow by them.

## When to use it

- One table is far larger than the others and is updated or deleted from all the time.
- `compare_with_twin` shows a loss that is worth more frequent cleaning.

## Approach

Lower the share at which this one table is cleaned, computed from its size and from how many rows
die in an hour. Compare it with a twin, a copy that was just built, before and some time after.

## Baseline implementation

[baseline.py](baseline.py) is the rule of the server for every table: 50 rows and a fifth.

## Optimized implementation

[optimized.py](optimized.py):

1. `upkeep_factor` starts from the share of dead rows you accept, and raises it if the table would
   otherwise be cleaned again and again without a pause.
2. `set_upkeep` writes it into the table and reads it back. `read_upkeep` also tells how many dead
   rows there are, and at how many the server begins.
3. `compare_with_twin` builds a copy with the same rows and indexes, compares the sizes, and drops
   it.

A table that has already grown is not made smaller by any of this. A full rewrite would do it, but
keeps everybody out while it runs, and is therefore not offered here.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from experiments.database.per_table_maintenance import (
    compare_with_twin,
    read_upkeep,
    set_upkeep,
    upkeep_factor,
)

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("CREATE TEMP TABLE visit (id integer PRIMARY KEY, place integer)")
    connection.execute("INSERT INTO visit SELECT n, n FROM generate_series(1, 5000) n")
    connection.execute("ANALYZE visit")
    connection.execute("UPDATE visit SET place = -place")
    print(f"{compare_with_twin(connection, 'visit').bloat:.0%} could be saved")
    print(read_upkeep(connection, "visit").due_at)
    print(set_upkeep(connection, "visit", upkeep_factor(5000, dead_per_hour=20)).due_at)
```

## Benchmark

```bash
velopt bench database.per_table_maintenance --quick
```

Every row of a table is updated once, in parts, and the table is cleaned when the rule says so.
`bloat` is what a fresh copy would save at the end, `cleanings` how often it was cleaned. It needs a
server and is skipped without one.

## Time complexity

A cleaning costs O(pages with dead rows + pages of all indexes). Halving the share doubles how often
that is paid.

## Space complexity

Dead rows take up to the chosen share of the table. The twin needs as much space as the table, for
as long as the comparison runs.

## Trade-offs

- **Why it is not recommended as a rule:** the space of dead rows is used again after each cleaning,
  so a table reaches its size and stays there. What a lower share saves is the difference between
  two such sizes, while every cleaning reads all indexes. Indexes that grew from updates in random
  order are hardly smaller afterwards.
- If old versions pile up although the server cleans often, a forgotten transaction or a replication
  slot holds them. No setting helps then; see `database.idle_transaction_limit`.
- Leaving a tenth of each page free (`fillfactor`) avoids dead index entries for updates that touch
  no indexed column, and may do more.

## Limitations

- **Nothing happens at once.** The server looks at its tables about once a minute.
- Only the share for dead rows is changed, not the one for new statistics or for freezing.
- The number of rows and of dead rows are estimates; a table that was never analysed counts as
  empty.
- The twin does not know `fillfactor` settings of the table and compares with full pages.
- PostgreSQL 18 has an upper bound for the number of dead rows (`autovacuum_vacuum_max_threshold`),
  which `due_at` does not know.
- A partitioned table has no rows of its own. Set the factor for each partition.
- `compare_with_twin` needs the right to create temporary tables, and holds back the cleaning of the
  whole database while it runs.
- `ValueError` for impossible numbers. Errors of the server are raised as they are.

## Tests

`tests/experiments/database/per_table_maintenance` checks the computed factor at its limits, that it
is read back and can be removed, that writers do not wait for the change, that the comparison finds
dead space and leaves nothing behind, and tables with generated and identity columns.
