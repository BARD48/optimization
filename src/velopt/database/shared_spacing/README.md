# One minimum distance for all processes

`database.shared_spacing`

## Problem

A service allows one call per second. Each process keeps a timer and waits a second between its own
calls. With five processes, the service gets five calls per second and starts to refuse them.

## When to use it

- Several processes call one target that wants a minimum distance between calls.
- They share a database, and a small write per call is nothing compared with the call itself.

## Approach

Keep one row per target: the time at which the next call may start. Take a slot by moving that time
on by one distance and remembering the old value, in a single statement. Then sleep until the slot
begins, without holding anything.

## Baseline implementation

[baseline.py](baseline.py) keeps the time of the next call in a dictionary of the process.

## Optimized implementation

[optimized.py](optimized.py):

1. One `INSERT ... ON CONFLICT DO UPDATE ... WHERE ... RETURNING` takes the slot. The first call of
   a target inserts the row; later ones set it to `max(next_at, now) + distance`.
2. The `WHERE` bounds the line: if the slot would be too far away, nothing changes and nothing is
   returned, and the caller gets `None`.
3. The clock is read after the write lock was granted, so waiting for the lock takes nothing off the
   distance. Times are whole microseconds, so nothing is lost to rounding.

## Usage

```python
import sqlite3
import time

from velopt.database import claim_slot, create_slots

connection = sqlite3.connect(":memory:")  # in real use: a file that all processes open
create_slots(connection)
for number in range(3):
    slot = claim_slot(connection, "api.example.org", distance=0.05, longest_wait=10)
    if slot is None:
        print("the line is too long, try later")
        continue
    time.sleep(slot.wait)
    print(f"call {number}")
connection.close()
```

In PostgreSQL the statement is the same, with `greatest` for `max` and `clock_timestamp()` as the
clock, so that machines whose clocks differ still agree.

## Benchmark

```bash
velopt bench database.shared_spacing --quick
```

Four processes, each played by a connection, call two targets on a clock made by hand. All calls are
served both ways. `too_close` counts those that start too soon after another. Time is not the point:
a dictionary is faster than any database.

## Time complexity

O(log targets) and one commit per call.

## Space complexity

One row per target.

## Trade-offs

- **Every call costs a write transaction**, and SQLite writes one at a time. That is fine for calls
  that take milliseconds and more, not for thousands per second.
- With a single process a timer in memory does the same for nothing.
- A distance is stricter than a rate: it allows no bursts. If the target allows "sixty per minute"
  in any pattern, a shared count per window uses it better.

## Limitations

- The distance is kept between *slots*. A caller that starts late (a slow machine, a long pause)
  comes closer to the next one. If two calls must never overlap, hold a lock during the call.
- A slot that was taken and not used is lost, also after a crash; the others are not blocked.
- All callers must use the same clock. If it is set back, the next slot seems far away until the
  clock has caught up: callers wait, or get `None`. The distance is kept.
- Raises `sqlite3.ProgrammingError` inside an open transaction, `sqlite3.OperationalError` if the
  write lock is not free in time, `ValueError` for a bad distance.
- One connection per thread. SQLite 3.35 or newer, for `RETURNING`.

## Tests

`tests/database/shared_spacing` lets threads with connections of their own take slots at once and
checks every distance; checks the limit of the line, separate targets, late callers, a clock that
was set back, a caller that dies with a slot, and that a busy database takes nothing.
