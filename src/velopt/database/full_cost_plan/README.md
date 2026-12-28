# Explain with the cost of the output

`database.full_cost_plan`

## Problem

`EXPLAIN ANALYZE` says two milliseconds, the program waits for eighty, and the network gets the
blame. But `EXPLAIN ANALYZE` throws the rows away before they are written out. Long values are not
fetched from where they are stored, and nothing is converted into the bytes a client gets. A change
to the list of columns, which would have helped, never shows in a plan.

## When to use it

- A query returns long texts, JSON, vectors or many rows, and its plan looks innocent.
- To decide between selecting a wide column and leaving it out.

## Approach

Let the server write out the result and count it, without sending it: `EXPLAIN (ANALYZE, SERIALIZE)`
exists since PostgreSQL 17. On an older server, run the statement a second time without `EXPLAIN`
and compare the times.

## Baseline implementation

[baseline.py](baseline.py) is `EXPLAIN (ANALYZE, BUFFERS)`.

## Optimized implementation

[optimized.py](optimized.py):

1. Asks for the version of the server and picks the way.
2. Runs the statement in a transaction, or a savepoint, that is always rolled back, so writes can be
   explained as well.
3. Sends the values as parameters, and the text in a form in which the server accepts one statement
   only. A second one after a semicolon is an error before anything has run.
4. On older servers, it takes the plan first, without a clock on every node, then times the complete
   answer of the plain statement. No value is turned into a Python object, so that is not counted.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import explain_with_output

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    query = "SELECT n, repeat('x', %s) FROM generate_series(1, 1000) n"
    full = explain_with_output(connection, query, (500,))
    print(full.plan["Node Type"], full.plan["Actual Rows"], full.output_bytes)
    print(f"{full.output_ms:.2f} of {full.run_ms:.2f} ms went into the output")
```

## Benchmark

```bash
velopt bench database.full_cost_plan --quick
```

A query that returns long texts is explained both ways. `output_bytes` is what the diagnosis knows
of the result. The time is not the point. It needs a server and is skipped without one.

## Time complexity

As the statement itself, O(rows + bytes of the result). By the client's way, twice.

## Space complexity

O(1) on the server, which counts the output and drops it. By the client's way the whole result is
held here.

## Trade-offs

- It is slower than `EXPLAIN ANALYZE`, because it does more of the real work. That is the purpose.
- The way to the client is still missing in the server's number. Multiply `output_bytes` by what
  your network does.
- What Python does with the rows is not measured by either way.

## Limitations

- **The statement really runs.** A rollback does not undo numbers drawn from a sequence, or what a
  function does outside. Locks are held until the end. For data that matters use a copy.
- When the server measures, `output_bytes` includes the few bytes around each row and is rounded up
  to a kilobyte.
- The client's way includes the network and is a difference between two runs. It is only good for a
  large effect.
- Only what `EXPLAIN` accepts: `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `MERGE` and the like. Utility
  commands are a syntax error.
- `run_ms` contains the overhead of `EXPLAIN` itself, a clock around every node.
- Errors of the statement are raised, and the connection can be used afterwards. `ValueError` if the
  server's way is asked for and the server is older than 17.

## Tests

`tests/database/full_cost_plan` checks both ways against the known size of a result with long
values, in both formats; that the usual plan does not contain it; that writes are undone, in and
outside of a transaction; that a second statement never runs; and errors.
