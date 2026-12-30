# Write a status when it changes

`database.status_on_change`

## Problem

A worker writes its status every second: "idle", "idle", "idle". The row never says anything new,
but every write is a transaction, a log entry and, in some databases, a dead version of the row that
has to be cleaned up. A hundred workers keep a database busy with nothing.

## When to use it

- A status, a progress or a heartbeat is written on a timer and is mostly the same as before.
- Readers want the current status and want to know whether the writer is still there.

## Approach

Write when the status changed. Repeat an unchanged one only after a fixed longest silence, and tell
the readers that time. A row that is older than it, plus one tick, belongs to a writer that stopped.

## Baseline implementation

[baseline.py](baseline.py) writes at every tick.

## Optimized implementation

[optimized.py](optimized.py):

- `StatusWriter.report` compares the status with the last one it wrote, on this side, so an
  unchanged status does not even reach the database. After a restart, or after a failed write, it
  does not know what is stored, and writes.
- `is_silent` is the reader's half of the agreement: longest silence, plus one tick, plus a margin.

`database.skip_noop_update` is something else: there the statement is sent, and the database decides
that the row need not be changed.

## Usage

```python
import sqlite3

from velopt.database import StatusWriter, is_silent

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE worker (name TEXT PRIMARY KEY, state TEXT, at TEXT)")


def write(state):
    with connection:
        connection.execute(
            "INSERT INTO worker VALUES ('w1', ?, datetime('now')) ON CONFLICT (name)"
            " DO UPDATE SET state = excluded.state, at = excluded.at",
            (state,),
        )


writer = StatusWriter(write, longest_silence=60)
print([writer.report(state) for state in ("idle", "idle", "busy", "busy", "idle")])

(age,) = connection.execute(
    "SELECT strftime('%s', 'now') - strftime('%s', at) FROM worker"
).fetchone()
print("silent" if is_silent(age, longest_silence=60, tick=1) else "alive")
connection.close()
```

## Benchmark

```bash
velopt bench database.status_on_change --quick
```

A worker ticks on a clock made by hand, and a reader looks every ten ticks. It must see the same
states, never raise a false alarm, and notice the end. `writes` is the figure that counts.

## Time complexity

One comparison per tick. The number of writes falls from the number of ticks to the number of
changes plus one per longest silence.

## Space complexity

A copy of the last status.

## Trade-offs

- **The end of a writer is noticed later**: after the longest silence instead of after a tick or
  two. Choose it by how quickly somebody would react.
- A status that differs at every tick, such as a counter or a time of day inside it, gains nothing.
  Leave such parts out or round them.
- If the status changes back and forth quickly, each change is written. Limit the rate apart if that
  hurts.

## Limitations

- "On change and after the longest silence" fits states, and also records that somebody looked at
  something. It does not fit records of deliberate acts: each of them must be kept.
- The writer trusts its memory. If somebody else changes or deletes the row, that stays so until the
  next change or the end of the longest silence.
- Take the time in the row and the reader's "now" from the same clock, best the database's.
  `StatusWriter` itself uses a monotonic clock only to measure its silence.
- An error of `write` reaches the caller of `report`, and the next report is written in any case.
- Not for several threads at once; give each worker a writer of its own.
- Raises `ValueError` for times that are not positive.

## Tests

`tests/database/status_on_change` plays ticks on a clock made by hand: first write, changes, the
longest silence to the second, a restart, failed writes, and a dictionary that the caller changes in
place. A random run shows that the reader never takes a living writer for a dead one.
