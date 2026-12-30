# A statement time limit for each role

`database.role_time_limits`

## Problem

A search without a condition, a join that went wrong: the statement runs for hours. The person who
sent it has closed the page long ago, but the server works on, the connection is taken, and twenty
of them stop the service. One limit for the whole server would end them, and every index build,
export and migration as well.

## When to use it

- Requests, reports and maintenance use the same server.
- Each kind of work has a role of its own, or can get one.

## Approach

Set `statement_timeout` for the roles, not for the server and not in the code: short for requests,
longer for reports, very long for maintenance. Then look from a new session whether it arrived.

## Baseline implementation

[baseline.py](baseline.py) connects and has the default, which is no limit.

## Optimized implementation

[optimized.py](optimized.py):

1. `limit_role` writes the limit into the role, for all databases or for one. It refuses roles that
   cannot log in: members do not inherit such a setting, so it would silently do nothing.
2. `verify_time_limit` reads the limit that a session really has. A connection string, a pooler or a
   later `SET` can replace the one of the role, and the error says which did.
3. The end of a statement is an ordinary error, `psycopg.errors.QueryCanceled`. The connection can
   be used again.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import limit_role, verify_time_limit

DSN = os.environ["VELOPT_TEST_DSN"]

with psycopg.connect(DSN, autocommit=True) as admin:
    admin.execute("CREATE ROLE velopt_usage LOGIN PASSWORD 'secret'")
    try:
        limit_role(admin, "velopt_usage", 5)
        conninfo = psycopg.conninfo.make_conninfo(DSN, user="velopt_usage", password="secret")
        with psycopg.connect(conninfo) as connection:
            print(verify_time_limit(connection, at_most=5), "seconds")
    finally:
        admin.execute("DROP ROLE velopt_usage")
```

## Benchmark

```bash
velopt bench database.role_time_limits --quick
```

A statement that would take a while, then a quick one on the same connection. Measured is how long
both take together. It needs a server and is skipped without one.

## Time complexity

A statement takes at most the limit. The limit itself costs a timer for each statement.

## Space complexity

O(1): one entry in the catalog for each role.

## Trade-offs

- Neither end is a repair. Find the statement in the server's log, where every cut one is written.
- A single long statement of a role with a short limit: set the limit for it alone with
  `database.statement_setting`.
- What differs from `database.idle_transaction_limit`: that one ends *sessions* that do nothing
  inside a transaction, this one *statements* that work too long. Use both.

## Limitations

- **It is a safety net and not a fence.** Every session may change its own limit with `SET`.
- It holds for sessions that start afterwards. Behind a pooler these are the pooler's.
- Each statement counts for itself. A transaction of a thousand short ones is not limited;
  `transaction_timeout` does that since PostgreSQL 17.
- The time includes waiting for locks. `database.bounded_lock_wait` limits that part alone.
- In a transaction, the cut statement ends the transaction like any other error. Roll it back.
- A dump (`pg_dump`) and migrations need the role for maintenance.
- `ValueError` for a role that does not exist or cannot log in, `TimeLimitMissing` (a
  `RuntimeError`), and `psycopg.errors.InsufficientPrivilege`.

## Tests

`tests/database/role_time_limits` makes roles of its own and reads the limit from new sessions;
checks that a statement is cut and the connection goes on, that the role for maintenance finishes
the same statement, the order in which limits win, their removal, and roles for which it would have
no effect.
