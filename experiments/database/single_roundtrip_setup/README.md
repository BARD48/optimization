# Session setup in one round trip

`database.single_roundtrip_setup`

**An experiment, not a recommendation.** It is safe and saves round trips, but only when a
connection is opened, and with a pool that is rare.

## Problem

Every new connection needs its settings: a role or a tenant for row security, limits, a search path.
One statement for each means one round trip for each, before the first query can run.

## When to use it

- The server is far away, so that a round trip is long, and
- connections are opened all the time, because there is no pool or a function starts anew for each
  request.

## Approach

`set_config(name, value, is_local)` is a function, so one `SELECT` can call it for all settings.
Those that protect data come first.

## Baseline implementation

[baseline.py](baseline.py) sends one `SELECT set_config(...)` for each setting.

## Optimized implementation

[optimized.py](optimized.py), `setup_session(connection, security, settings)`, sends a single one.
Names and values are parameters. A name that is given twice is refused, so a setting cannot replace
one that protects data. If the server refuses one value, none of the settings holds.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from experiments.database.single_roundtrip_setup import setup_session

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    setup_session(
        connection,
        security={"default_transaction_read_only": "on"},
        settings={"statement_timeout": "30s", "timezone": "UTC"},
    )
    print(connection.execute("SHOW statement_timeout").fetchone())  # ('30s',)
```

With `psycopg_pool`, call it in the pool's `configure` function.

## Benchmark

```bash
velopt bench database.single_roundtrip_setup --quick
```

Connections are opened, set up both ways and closed. The settings must be equal; `setup_statements`
counts what was sent. It needs a server and is skipped without one.

## Time complexity

One round trip instead of one for each setting. The server does the same work.

## Space complexity

O(settings).

## Trade-offs

**Why it is not recommended:** a pool sets up a connection once and then uses it for a long time, so
what is saved is a few round trips in the life of a connection. Opening it takes several round
trips, a login and a new process, and all of that remains. Against the gain stands an error message
that does not say which setting was refused.

What helps instead: fewer new connections, that means a pool. Settings that are the same for all
connections belong to the role (`ALTER ROLE ... SET`) or into the `options` of the connection
string: they need no round trip at all.

## Limitations

- PostgreSQL calls the functions in the order of the list. It does so in all versions, but the
  manual does not promise it.
- After an error the session has none of the settings. Close it.
- Some settings can be made only at the start of the server or by an administrator; the server
  refuses them.
- Settings of a session are lost behind a pooler that gives each transaction to another session.

## Tests

`tests/experiments/database/single_roundtrip_setup` compares all settings with the baseline, checks
that the role is in force before the other settings are made, that a refused value leaves nothing
behind, and that a rollback does not take the settings back.
