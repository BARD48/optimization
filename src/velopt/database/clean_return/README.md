# Connections that come back clean

`database.clean_return`

## Problem

A pooled connection carries more than its wire from one user to the next: an open transaction, a
changed setting, a temporary table that hides a real one, a row factory, a half-read cursor that
still sees the past. The user who is hit has done nothing wrong, and the error appears far away
from its cause.

## When to use it

- Several parts of a program, or several people's code, share a pool.
- Connections are long-lived and their users change settings, make temporary tables or use
  transactions of their own.

## Approach

Do not trust, prove. Note the state of a connection when it is new. On return undo what can be
undone, read the state again and compare. If it differs, or if anything fails on the way, throw the
connection away and open a new one when it is needed.

## Baseline implementation

[baseline.py](baseline.py) is a pool that puts connections back as they are.

## Optimized implementation

[optimized.py](optimized.py), on every return:

1. Removes callbacks, sets the row and text factory back and rolls back an open transaction.
2. Interrupts the connection. That does nothing to an idle one, but if a statement of the old user
   is still half read, the next query fails, and the connection is not reused.
3. Reads the state. If it differs, it sets changed settings back, drops new temporary objects,
   detaches new files, and reads the state again.
4. Only an exact match goes back to the pool; `discarded` counts the rest.

## Usage

```python
import sqlite3

from velopt.database import CleanPool


def connect():
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("PRAGMA foreign_keys = 1")
    return connection


with CleanPool(connect, size=2) as pool:
    with pool.connection(timeout=5) as connection:
        connection.execute("PRAGMA foreign_keys = 0")
        connection.execute("CREATE TEMP TABLE leftover (x)")
    with pool.connection() as connection:
        print(connection.execute("PRAGMA foreign_keys").fetchone())  # (1,)
    print(pool.discarded)  # 0: everything could be set back
```

With `psycopg_pool`, pass a function as `reset=` that does the same: the pool already rolls back,
so run `DISCARD ALL` in it (in autocommit mode), and raise to have the connection thrown away.

## Benchmark

```bash
velopt bench database.clean_return --quick
```

First many well-behaved uses, whose answers must be equal, then four users who leave something
behind. `surprises` counts what their successors noticed. The check makes each use slower.

## Time complexity

O(number of settings + number of temporary objects) for a return.

## Space complexity

O(1) per connection for the noted state.

## Trade-offs

- **It costs more than a dozen tiny statements on each return.** They are local for SQLite; for uses
  that do real work it does not show, for a pool that is entered for a single key lookup it does.
- If every user is a few lines of your own that you can read, a plain `rollback()` may be enough.
- With a server, one `DISCARD ALL` does the reset in a single round trip, and also throws away
  prepared statements.

## Limitations

- What the user *committed* stays, of course; that is data, not state.
- Not noticed: changed content of temporary tables that `connect` made, functions and collations
  that a user registered, and settings that are not in `pragmas`.
- `PRAGMA case_sensitive_like` can neither be read nor set back safely, so its change is found by a
  test query and costs the connection.
- `PoolBusy` (a `TimeoutError`) after `timeout` seconds; `RuntimeError` once the pool is closed; an
  error of `connect` reaches the caller, and the slot is free again.
- `connect` must not leave a transaction open, so `autocommit=False` (Python 3.12) is refused.
- For threads. The connection must be opened with `check_same_thread=False`; it serves one user at a
  time. An error in the block is passed on after the reset.

## Tests

`tests/database/clean_return` lets users leave each kind of state behind and compares the next
user's view with that of a new connection; checks what cannot be undone, errors in the block and in
the reset, a connection the user closed, many threads, the limit of the pool and its closing.
