# Refresh after a change, in one process

`database.dirty_refresh`

## Problem

Totals, search tables or statistics are derived from other tables and refreshed by a timer. Every
process of the application has that timer, so the same work is done many times, and also when
nothing has changed since the last time.

## When to use it

- Refreshing is costly and the source changes less often than the timer fires.
- Several processes or servers run the same timer.
- The derived data may be out of date for a known time.

## Approach

Keep two numbers in the database: the version of the source and the version last refreshed. A writer
raises the first in the transaction that changes the source. A process that wants to refresh
compares the two, and claims the work in one transaction that also notes the time. The others see
the claim and do nothing.

## Baseline implementation

[baseline.py](baseline.py) refreshes each time it is asked.

## Optimized implementation

[optimized.py](optimized.py) offers `RefreshGate`:

- `mark()` belongs to the writer's transaction: no change without a mark, no mark for a change that
  was rolled back.
- `refresh(action)` first looks without a lock, so asking costs one read. Then it claims under the
  write lock and commits the claim before the work starts.
- After the work it notes the version it had claimed, not the newest one. A mark set in between
  stays open and leads to another refresh.
- There is no lock to clean up after a crash. The work is free again when the interval is over.
- If a refresh took longer than the interval and another one began, the late one sets a new mark,
  because its older result may have overwritten the newer one.

## Usage

```python
import sqlite3

from velopt.database import RefreshGate

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE sales (amount INTEGER)")
connection.execute("CREATE TABLE total (id INTEGER PRIMARY KEY, amount INTEGER)")

gate = RefreshGate(connection, "total", interval=0)
gate.create()


def refresh():
    connection.execute("REPLACE INTO total SELECT 1, sum(amount) FROM sales")


with connection:
    connection.execute("INSERT INTO sales VALUES (5)")
    gate.mark()

print(gate.refresh(refresh), gate.refresh(refresh))
print(connection.execute("SELECT amount FROM total").fetchone())
connection.close()
```

## Benchmark

```bash
velopt bench database.dirty_refresh --quick
```

Eight processes ask ten times, and the source changes twice. `refreshes` counts how often the work
was done. A clock that the benchmark sets replaces the waiting.

## Time complexity

A question costs one read by key. Refreshes: at most one per change and at most one per interval,
instead of processes times rounds.

## Space complexity

One row for each kind of derived data.

## Trade-offs

- Every writer has to call `mark()`. A writer that forgets it leaves old data in place, so put the
  call into a trigger, or refresh now and then without a mark.
- Writers of one source update the same row and wait for each other until commit. SQLite has one
  writer at a time anyway. On a server with many short writers, append a row to a table of marks
  and let the refresher delete the ones it has read.
- After a failure the next try waits for the interval.
- If only a few keys changed, updating those in the writer's transaction may be simpler, see
  `database.precompute_on_write`.

## Limitations

- An interval shorter than the refresh allows two refreshes at the same time. The result is right
  in the end, but work is repeated.
- The clocks of the servers must agree up to a small part of the interval, or use the clock of the
  database.
- `action` must read the source after it was called, not use data loaded before.
- `refresh()` with an open transaction raises `RuntimeError`, `mark()` without `create()` raises
  `LookupError`.
- One object for each connection, not shared between threads.
- Other databases: the same tables and steps work. Claim with one
  `UPDATE ... WHERE changed > refreshed AND ...` and look at the number of rows, or lock the row
  with `SELECT ... FOR UPDATE`. PostgreSQL can refresh a materialized view as the action.

## Tests

`tests/database/dirty_refresh` checks that nothing runs without a change; that marks follow commit
and rollback; the interval, also with a clock set back; that a mark set during a refresh is not
lost; failures; a late refresh that was overtaken; one refresher among many threads with their own
connections; that asking takes no write lock; and refused arguments.
