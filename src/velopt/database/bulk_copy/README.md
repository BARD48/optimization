# Load rows with COPY

`database.bulk_copy`

## Problem

A program loads thousands of rows with `INSERT`. Even when the driver sends many at once, the server
starts, plans and ends a statement for each row, and every number is written as text on one side and
parsed on the other.

## When to use it

- Hundreds of rows or more go into one table: imports, staging tables, copies between systems.
- All or nothing is what you want.
- The rows come from a file or another query and should not all be in memory.

## Approach

`COPY ... FROM STDIN` is one statement that reads a stream of rows. In its binary format most values
are sent as the server stores them. Use that when all columns have types for which it is safe, and
the text format otherwise.

## Baseline implementation

[baseline.py](baseline.py) uses `executemany`, which in psycopg 3 already sends rows without waiting
for each answer.

## Optimized implementation

[optimized.py](optimized.py), `copy_rows`:

- It asks the catalog for the column types and chooses the binary format if they are all in
  `BINARY_TYPES`.
- It writes row by row from any iterable, so a generator never becomes a list.
- It runs in a transaction, or in a savepoint when one is open already. An error leaves no row
  behind, and carries a note that says at which row it happened.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import copy_rows

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute("CREATE TEMP TABLE item (id bigint, name text)")
    rows = ((number, f"item {number}") for number in range(1000))
    print(copy_rows(connection, "item", ["id", "name"], rows))
```

Run the example with `velopt demo database.bulk_copy`.

## Benchmark

```bash
velopt bench database.bulk_copy --quick
```

The same rows are loaded with `executemany`, with `COPY` as text and with binary `COPY`. A checksum
of the whole table must be equal. It needs a server and is skipped without one.

## Time complexity

O(n) in every way; what differs is the work for each row.

## Space complexity

O(1): one buffer, however many rows there are.

## Trade-offs

- For a handful of rows the extra statements (a transaction and a look into the catalog) cost more
  than they save.
- `COPY` cannot update rows that exist, and returns no generated keys. Load into a temporary table
  and continue with `INSERT ... SELECT ... ON CONFLICT`.
- Indexes, triggers and constraints cost the same as with `INSERT`. For a very large load they can
  dominate.

## Limitations

- The binary format is strict. A `str` for a number, or a `datetime` without a time zone for
  `timestamptz`, is an error, where text would be converted. Pass `binary=False` if your values need
  that.
- As text, a `datetime` *with* a time zone loses it when the column is a plain `timestamp`. `INSERT`
  converts it to the session's time zone, binary `COPY` refuses it.
- One wrong row stops the whole load. For dirty input, copy into a table of text columns first and
  check there.
- `table` and `columns` are quoted; the table name is split at dots into schema and table.
- A connection belongs to one thread at a time. Do not use it for anything else inside the
  generator.

## Tests

`tests/database/bulk_copy` compares the table with the one `INSERT` makes, for fourteen types with
extreme values, missing values and special characters; checks that values of a wrong type are
refused, that an error at the last row leaves nothing, that an outer transaction survives, and that
memory does not grow with the number of rows.
