# Parents and children in few round trips

`database.pipelined_writes`

## Problem

Saving a document with its sections and their tags means rows in three tables. Programs insert the
parent, wait, insert a child, wait, insert its details, wait. Each wait is a round trip in which
nothing happens, and with a server a few milliseconds away they add up to nearly the whole time.

## When to use it

- One change writes many rows to several tables that depend on each other.
- The server is on another machine.
- Everything must be saved, or nothing.

## Approach

The answers to these statements are needed only to know that nothing failed. So send all statements
one after the other and read the answers together. The server runs them in the order they were sent,
so parents before children is enough. Make the keys first, so that no statement needs the answer of
another.

## Baseline implementation

[baseline.py](baseline.py) runs one statement for each row and waits for its answer.

## Optimized implementation

[optimized.py](optimized.py):

- `write_family` takes a list of `Step`s, each a statement with its rows. It sends them in pipeline
  mode, `batch` statements for each round trip, in one transaction.
- When something fails, all is rolled back, and `WriteFailed` names the step and the row. The
  server's error is its cause.
- `reserve_ids` takes keys from a table's sequence, all in one round trip.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import Step, reserve_ids, write_family

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute("CREATE TEMP TABLE book (id serial PRIMARY KEY, title text)")
    connection.execute("CREATE TEMP TABLE page (book_id int REFERENCES book, body text)")
    books = reserve_ids(connection, "book", "id", 2)
    written = write_family(
        connection,
        [
            Step("books", "INSERT INTO book VALUES (%s, %s)", [(key, "title") for key in books]),
            Step(
                "pages",
                "INSERT INTO page VALUES (%s, %s)",
                [(key, f"page {n}") for key in books for n in range(50)],
            ),
        ],
    )
    print(written)
```

Run the example with `velopt demo database.pipelined_writes`.

## Benchmark

```bash
velopt bench database.pipelined_writes --quick
```

The same orders, lines and notes are written row by row and in a pipeline. The result of joining the
three tables must be equal. It needs a server and is skipped without one. On the same machine a
round trip is short, so the gain with a distant server is larger.

## Time complexity

O(n) statements in both ways, but about `n / batch` round trips instead of `n`.

## Space complexity

O(batch): one small answer object for each statement that is on its way.

## Trade-offs

- For many rows of a *single* table, `INSERT` with several rows, or `COPY` (`database.bulk_copy`),
  is faster still.
- If a statement needs a value that an earlier one returns, it cannot be in the same pipeline.
  Reserve the keys or make them in the program.
- For two or three rows there is little to gain.

## Limitations

- Pipeline mode needs libpq 14 or later, and a pooler that supports it if there is one. Otherwise
  psycopg raises `NotSupportedError`.
- A constraint that is checked at the end of the transaction (`DEFERRABLE INITIALLY DEFERRED`) fails
  at the commit. That error is raised as it is, without a row.
- Reserved ids are used up when the transaction rolls back. For a column that is `GENERATED ALWAYS`,
  the insert needs `OVERRIDING SYSTEM VALUE`.
- Errors made while the rows are produced are raised unchanged; everything is rolled back then, too.
- One connection for one thread at a time.

## Tests

`tests/database/pipelined_writes` compares rows and order with the baseline for several batch sizes,
puts a bad row at different places and checks that it is named and nothing is left, and covers
values the driver cannot send, an outer transaction, conflicts, round trips and reserved ids.
