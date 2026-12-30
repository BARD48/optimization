# Force long values out of the row

`database.out_of_line_values`

**An experiment, not a recommendation.** It is safe. It moves the cost from one kind of query to
the other, and [side_table](../../../src/velopt/database/side_table/README.md) does so in a clearer
way.

## Problem

A table has a few small, busy columns and one long text. A scan that needs only the small ones reads
the texts as well, if they are stored in the same pages.

## When to use it

- Values have a length at which they fit into the row after compression, so that the server leaves
  them there, and most queries do not want them.
- The table cannot be split, because other programs use it as it is.

## Approach

Change where the server puts long values: `ALTER TABLE ... ALTER COLUMN ... SET STORAGE EXTERNAL`
stores them apart and uncompressed. Together with a lower `toast_tuple_target`, compressed values
move out as well.

## Baseline implementation

[baseline.py](baseline.py) is the default. In a row of more than about 2 kB, long values are
compressed, and then moved to a second table until the row is short enough. Really long values are
stored apart already.

## Optimized implementation

[optimized.py](optimized.py): `store_apart` changes the setting and returns what the catalog says
afterwards. With `compressed=True` it keeps the compression and lowers the size that rows are
reduced to. `read_storage` shows what holds for the next write.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from experiments.database.out_of_line_values import read_storage, store_apart

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute("CREATE TEMP TABLE doc (id integer, body text)")
    print(read_storage(connection, "doc", "body"))
    print(store_apart(connection, "doc", "body", compressed=True))
```

## Benchmark

```bash
velopt bench database.out_of_line_values --quick
```

Texts of mixed length are stored in three ways. `narrow_pages` is what a scan of a small column
visits, `wide_pages` what one visits that needs the texts. It needs a server and is skipped without
one.

## Time complexity

A narrow scan is O(pages of the table without the values). Each value that is wanted costs a lookup
in the index of the second table, in addition to its own pages.

## Space complexity

Uncompressed values take their full length. Compressed ones take a little more than before, because
each part of a value has a header.

## Trade-offs

- **Why it is not recommended:** for long values nothing changes for the narrow scan, because the
  server had already moved them. For values in the middle it does, and there every query that wants
  the text pays with more pages and a lookup for each one. Which of the two is more frequent is
  not visible in the definition of the table, and changes with the program.
- Uncompressed values take more pages and save the work of unpacking them. With all pages in memory
  that can even make reading them faster; from a disk the pages decide.
- An index that covers the small columns makes the narrow query independent of the texts, without a
  change to how anything is stored.
- A table of its own for the texts shows in every query who reads them.
- `EXTERNAL` has one use of its own: `substr` on a long value reads only the part that is asked for.

## Limitations

- **It holds for new values only.** `UPDATE doc SET body = body` changes nothing, because the server
  keeps the stored value. The value must really be written again.
- Rows below about 2 kB are never touched, whatever the setting is.
- `toast_tuple_target` belongs to the table and concerns its other long columns.
- The change needs an exclusive lock on the table for a moment.
- `ValueError` for a column that does not exist, `psycopg.Error` for types that are never stored
  apart, such as numbers.

## Tests

`tests/experiments/database/out_of_line_values` checks that values stay the same, that the setting
is read back, where values of three lengths end up in each way, and that existing rows stay where
they are.
