# Try a change and roll it back

`database.trial_in_transaction`

## Problem

Would this index help? What does this new definition do to the plans? A copy of the database costs
space and time the server may not have, and making the change live shows it to everybody.

## When to use it

- The question needs the real data and its statistics.
- The statements can be rolled back, and the table can bear a short lock.
- The database is one where a few seconds without writes to that table are acceptable.

Take `database.capture_statements` to see what your code sends and how the present schema plans it;
take this one to try a change of the schema itself.

## Approach

PostgreSQL rolls back changes of definitions too. Change inside a transaction, read plans and
counters on the same session, and always roll back. Watch from a second session, and give up as soon
as anybody waits.

## Baseline implementation

[baseline.py](baseline.py) commits the change, reads, and undoes it. Others see it in between.

## Optimized implementation

[optimized.py](optimized.py):

1. Refuses statements that cannot be rolled back, such as `CREATE INDEX CONCURRENTLY`, `VACUUM` or
   `COMMIT`.
2. Sets a short `lock_timeout` and a statement time limit for the trial only.
3. Runs the change and your `inspect(session)` inside a transaction that is always rolled back.
4. A watcher thread cancels the trial, or ends its session, when another session waits for it.
5. Asks the server afterwards whether the transaction was committed, and raises if it was.

It reports the locks that were taken and warns with `LocksHeldWarning` about those that stop
writers of a table that already existed.

## Usage

```python
from velopt.database import TrialRefused, check_statement

check_statement("CREATE INDEX job_owner ON job (owner)")
try:
    check_statement("CREATE INDEX CONCURRENTLY job_owner ON job (owner)")
except TrialRefused as error:
    print(error)
```

With a server (psycopg):

```text
trial = trial_change(
    lambda: psycopg.connect(dsn),
    ["CREATE INDEX job_owner ON job (owner)"],
    lambda session: session.execute("EXPLAIN SELECT * FROM job WHERE owner = 7").fetchall(),
)
```

## Benchmark

```bash
velopt bench database.trial_in_transaction --quick
```

The same plan is read in both ways. `change_seen_by_others` asks from a third session, during the
look, whether the new index exists for it.

## Time complexity

That of the change itself, for example O(n log n) for a new index, plus the queries you inspect.

## Space complexity

The new index or table exists until the rollback, so the disk space is needed for that long.

## Trade-offs

- **Writers of the table wait while a plain index builds.** The watcher then gives the trial up, so
  on a busy table it will seldom finish. Choose a quiet hour or a replica of the schema.
- `ALTER TABLE` mostly stops readers too.
- Time measured inside the trial includes a cold new index and is not the time in service.
- Work done for the trial leaves dead rows and write-ahead log behind.

## Limitations

- PostgreSQL only, psycopg 3, a role that may change the schema.
- Sequences keep advanced values; functions with effects outside the database are not undone.
- The statement check is a safety net, not a parser: a function that you call may still do what it
  likes, and `inspect` must only read. A commit is detected afterwards, not prevented.
- A session ended by the watcher raises `TrialAbandoned`; its connection is gone.
- Waiting is noticed within `check_every` seconds plus the query time of the watcher.
- One trial per call; the call itself is safe to make from any thread.

## Tests

`tests/database/trial_in_transaction` covers the refused statements without a server, and on
PostgreSQL the changed plan inside, an unchanged schema afterwards, a busy lock, a waiting writer
while the trial runs or is idle, an error inside, and a callback that commits.
