# Ask before claiming

`database.peek_before_claim`

## Problem

Workers poll a job table. Most ticks find nothing, but each one opens a session and runs the whole
claiming statement, which sorts, locks and writes, only to change no row. Twenty idle workers keep a
database busy with nothing.

## When to use it

- Workers poll, and most ticks are idle.
- Claiming a job is a write or a costly statement.
- A delay of up to a few seconds after a quiet time does not matter.

## Approach

Keep one connection open. On each tick ask a cheap question first: is there a row that satisfies the
claim's condition? Run the claim only if the answer is yes. The claim still decides alone who gets
the job, so a wrong "yes" is harmless. After idle ticks wait longer, after work wait briefly.

## Baseline implementation

[baseline.py](baseline.py) opens a connection on every tick, runs the claiming statement, commits
and closes.

## Optimized implementation

[optimized.py](optimized.py), `PollingClaimer`:

- The condition is given once, as `ready`, and used for both the `EXISTS` question and the claim, so
  they cannot drift apart.
- An idle tick is one read. No transaction stays open between ticks.
- After an error the connection is dropped, and the next tick opens a new one.
- `pause` says how long to wait before the next tick. It doubles up to a limit while there is
  nothing to do.

## Usage

```python
import sqlite3
import tempfile
from pathlib import Path

from velopt.database import PollingClaimer

folder = tempfile.mkdtemp()
database = Path(folder, "jobs.db")
with sqlite3.connect(database) as setup:
    setup.execute("CREATE TABLE job (id INTEGER PRIMARY KEY, state TEXT, payload TEXT)")
    setup.execute("INSERT INTO job VALUES (1, 'waiting', 'send the letter')")
setup.close()

poller = PollingClaimer(
    lambda: sqlite3.connect(database),
    table="job",
    ready="state = 'waiting'",
    claim="""
        UPDATE {table} SET state = 'taken'
        WHERE id = (SELECT id FROM {table} WHERE {ready} ORDER BY id LIMIT 1)
        RETURNING id, payload
    """,
)
print(poller.tick())  # (1, 'send the letter')
print(poller.tick(), poller.pause)  # None 0.4: in a loop, sleep this long
poller.close()
```

Run the example with `velopt demo database.peek_before_claim`.

## Benchmark

```bash
velopt bench database.peek_before_claim --quick
```

The same ticks on the same table, of which one in twenty finds a job. The claimed jobs must be the
same, in the same order. `connections` and `claiming_statements` show the work that is left out.
Both variants run without pauses between ticks.

## Time complexity

An idle tick is one look into an index, O(log n), if there is one that fits `ready`. Without it both
ways read the table.

## Space complexity

One open connection for each poller.

## Trade-offs

- A tick that finds work sends one statement more. If most ticks find work, leave the question out.
- One connection stays open for each worker. If connections are the scarce thing, let one poller
  hand jobs to many workers.
- After a quiet time a new job waits up to `longest_pause`. Where the database can notify (`LISTEN`
  in PostgreSQL), use that to end the pause early.

## Limitations

- `table`, `ready` and `claim` are SQL text and must come from the program, never from a user.
  Values go through `parameters`.
- `tick` raises database errors after dropping the connection. The caller decides whether to go on;
  `pause` grows then, too.
- `None` can also mean that another worker was faster.
- A worker that dies after its claim leaves the job claimed. For leases see
  `database.skip_locked_queue`.
- One poller belongs to one thread. `RETURNING` needs SQLite 3.35 or later; the idea works with any
  database.

## Tests

`tests/database/peek_before_claim` compares the claimed jobs with the baseline, checks which
statements an idle tick sends, lets a rival take the job between question and claim, runs workers in
parallel, and breaks the connection.
