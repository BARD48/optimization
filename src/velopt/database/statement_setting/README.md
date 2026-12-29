# A setting for one block

`database.statement_setting`

## Problem

One report needs more `work_mem`, one lookup a different planner option, one query the name of the
tenant. `SET` changes them for the whole session. On a pooled connection the next user inherits the
value when the `RESET` is forgotten or never reached, and a `RESET` that does run goes back to the
default, not to what was there before.

## When to use it

- A few statements need another planner option, memory limit, time limit or application setting.
- Connections come from a pool.
- The change must never leak, also when something fails.

## Approach

Let the transaction clean up. `SET LOCAL` ends with the transaction, whatever happens. Inside a
larger transaction, use a savepoint: going back to it undoes the setting, and after success the old
value is put back.

## Baseline implementation

[baseline.py](baseline.py) runs `SET` before the block and `RESET` after it.

## Optimized implementation

[optimized.py](optimized.py), `with_setting(connection, name, value)`:

- Without an open transaction it opens one. Its end is the end of the setting; nothing has to be
  restored.
- In an open transaction it opens a savepoint, reads the old value, and puts it back after success.
  After an error the savepoint does that.
- It calls `set_config` with parameters. `SET` takes no parameters, so programs build its text by
  hand, which invites injection.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import with_setting

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    show = "SELECT current_setting('work_mem')"
    with with_setting(connection, "work_mem", "64MB"):
        print(connection.execute(show).fetchone())  # ('64MB',)
    print(connection.execute(show).fetchone())  # as before
```

Run the example with `velopt demo database.statement_setting`.

## Benchmark

```bash
velopt bench database.statement_setting --quick
```

The same queries run with a setting of their own on a session that has set another value. The rows,
which contain the setting, must be equal. `changed_outside` counts how often the session's value was
gone afterwards. It needs a server and is skipped without one.

## Time complexity

O(1): four short statements for each block, where `SET` and `RESET` are two.

## Space complexity

O(1).

## Trade-offs

- It costs one or two round trips more than `SET` and `RESET`. It is there to be correct.
- If all queries of a program need the value, set it for the role or in the connection string and
  pay nothing.
- The block is a transaction: do not wait for other services in it, and keep it short.
- A good case for one block is `jit`. When the planner expects far more rows than there are, a
  frequent cheap statement is compiled just in time on every call, and compiling can cost far more
  than running. `with_setting(connection, "jit", "off")` turns it off for that statement alone;
  `EXPLAIN ANALYZE` shows a `JIT:` part where it happens.

## Limitations

- The transaction commits at the end of the block. Statements that cannot run in a transaction
  (`VACUUM`, `CREATE INDEX CONCURRENTLY`) cannot be used in it.
- An application setting that was never set (`app.tenant`) is the empty string afterwards and not
  missing. That is how PostgreSQL treats such names; test for both.
- Some settings cannot be changed in a session at all. The server's error is raised, and the block
  does not run.
- One connection for one thread at a time.

## Tests

`tests/database/statement_setting` checks the value in the block, after success, after errors of the
server and of the program, in nested blocks and in the middle of a transaction, and that names and
values with SQL in them do no harm.
