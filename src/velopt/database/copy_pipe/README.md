# Pipe a table from server to server

`database.copy_pipe`

## Problem

Rows are to move from one database to another. The program selects them and inserts them: every
value is parsed into a Python object and written out again, only to be the same value on the other
side. Some values do not even survive it, because the type has no exact counterpart in Python.

## When to use it

- A table, or a view over it, goes to another server, database or schema, and stays as it is.
- Both tables have the same columns.

## Approach

`COPY ... TO STDOUT` in binary on one side, `COPY ... FROM STDIN` in binary on the other. The
program passes the bytes on in blocks and never opens a row.

## Baseline implementation

[baseline.py](baseline.py) reads batches from a server-side cursor and writes them with
`executemany`.

## Optimized implementation

[optimized.py](optimized.py):

1. Compares the columns of both tables by name, type and size, since the stream itself names
   nothing. Generated columns are left out on both sides; the target computes its own.
2. Lists the columns explicitly in both statements, so their order in the tables does not matter.
3. Reads with one statement, which sees one state of the source, and writes blocks of a fixed size.
4. Compares the numbers of rows that the two servers report. If a trigger dropped some on the way,
   that is an error, too.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import pipe_table

DSN = os.environ["VELOPT_TEST_DSN"]  # in real use two different servers

with psycopg.connect(DSN) as source, psycopg.connect(DSN) as target:
    for connection in (source, target):
        connection.execute("CREATE TEMP TABLE item (id bigint, name text)")
    source.execute("INSERT INTO item SELECT n, 'item ' || n FROM generate_series(1, 1000) n")
    print(pipe_table(source, target, "item"))
```

## Benchmark

```bash
velopt bench database.copy_pipe --quick
```

A table with six columns of different types is moved both ways. The target's checksum must be equal.
It needs a server and is skipped without one.

## Time complexity

O(bytes) either way. The pipe does no work per value in the program.

## Space complexity

One block, plus the longest row.

## Trade-offs

- If rows are changed or chosen on the way, let the source do it in a view. If the program must see
  them, `database.bulk_copy` writes what you compute.
- For a handful of rows, looking up the columns costs more than it saves.
- `pg_dump` and logical replication move whole databases, with indexes and definitions. This moves
  the rows of one table inside your program, in a transaction of yours.

## Limitations

- **The binary format is meant for servers of the same major version.** The common types have not
  changed for a long time, but nothing promises it. Test it before a move between versions.
- Types are compared by name. Arrays of types you defined yourself carry a number that differs
  between databases; the target refuses them.
- Both connections must use the same `client_encoding`.
- Sequences are not moved. After copying numbers into an identity column, set its sequence.
- Indexes, triggers and foreign keys of the target work row by row as always. For a large table
  create the indexes afterwards.
- `TablesDiffer` (a `ValueError`) for columns that do not fit, `psycopg.Error` from the servers. The
  target is as it was in both cases. The source is only read.
- Both connections are busy until the end, and belong to one thread at a time.

## Tests

`tests/database/copy_pipe` compares checksums for twenty types with extreme values, some of which
Python cannot hold; checks columns in another order, generated and identity columns, every kind of
mismatch, errors in the middle on either side, a cut connection, rows dropped by a trigger, and
writes to the source during the copy.
