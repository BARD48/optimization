# The plan for a value, when the values are skewed

`database.custom_plan`

## Problem

Drivers prepare a query that is used often. The server plans it for its values a few times, and then
may keep one *generic* plan that ignores them. In a column where nearly all rows have the same
value, that plan is made for an average that no real value has. "The last ten jobs with this state"
is a good example: for the common state the server walks back from the newest job and is done at
once; for a rare state the same walk goes through the whole table, although an index on the state
would find the few rows directly. It starts after some calls, so a query that was fast in the
console is slow in the program.

## When to use it

- A few values are very common and others are rare: states, types, tenants of very different size.
- The query is fast with the values written into it and slow from the program.
- `pg_prepared_statements` shows a growing number in `generic_plans` for it.

## Approach

`plan_cache_mode` takes the choice away from the server: always a plan for the values, or always the
generic one. Set for the whole server or role it would change every query. Set for one call, inside
a transaction that ends with the call, it changes only the query that needs it.

## Baseline implementation

[baseline.py](baseline.py) runs the query. Driver and server decide.

## Optimized implementation

[optimized.py](optimized.py), `run_with_plan(connection, query, params, *, plan="custom")`, sets the
mode for this call, runs the prepared query and returns its rows. In an open transaction it uses a
savepoint and puts the old mode back. On an idle connection in autocommit mode the setting and the
query are sent together, which makes them one transaction. `plan="generic"` is the opposite: plan
once, for a query whose planning costs more than it saves.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import run_with_plan

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute(
        "CREATE TEMP TABLE job AS SELECT 'done' AS status FROM generate_series(1, 99)"
    )
    connection.execute("INSERT INTO job VALUES ('failed')")
    print(run_with_plan(connection, "SELECT count(*) FROM job WHERE status = %s", ["failed"]))
```

The example prints both plans: `velopt demo database.custom_plan`.

## Benchmark

```bash
velopt bench database.custom_plan --quick
```

A session has asked for the common value several times and now asks for the rare one. The rows must
be equal; `generic_plans` counts how many calls used the generic plan. It needs a server and is
skipped without one.

## Time complexity

For `r` matching rows of `n`: O(log n + r) with the index, up to O(n) with the generic plan. Each
call is planned anew. It is one round trip on an idle connection in autocommit mode; otherwise the
begin, the setting and the end are round trips of their own.

## Space complexity

O(1) beside the result.

## Trade-offs

- For a query that the program sends itself, `connection.execute(query, params, prepare=False)` also
  gives a plan for the values. The text is then parsed on every call, but nothing has to be set,
  which is less work inside an open transaction.
- `run_with_plan` is for what `prepare=False` cannot do: queries inside PL/pgSQL functions, whose
  plans the server caches as well, and `plan="generic"`.
- For one rare value that is known in advance, a partial index (`WHERE status = 'failed'`) with the
  value written into the query is better still.
- Under row security the policy is part of the walk. A condition that reads a session setting is
  then evaluated for every row the generic plan passes, and only for the few rows that the plan for
  the value finds. Such a statement is fast for its first calls and slow after the server has
  changed to the generic plan.

## Limitations

- PostgreSQL 12 or newer.
- It chooses between two ways to plan. When the statistics are wrong or old, both plans can be bad:
  `ANALYZE` first.
- `ValueError` for another `plan`. On an idle connection the call is its own transaction and
  commits, whatever the query writes.
- A pooler that gives each transaction to another session must support prepared statements.
- One connection for one thread at a time.

## Tests

`tests/database/custom_plan` compares rows, reads the plan and the counters of the server for common
and rare values, does the same for a query inside a function, and checks that the session, an outer
transaction and a failed query leave the mode as it was.
