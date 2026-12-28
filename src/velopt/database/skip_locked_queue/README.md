# A queue whose workers do not wait for each other

`database.skip_locked_queue`

## Problem

Several workers take jobs from a table. Each looks for the first waiting row and locks it, so all of
them want the same row: one gets it, the others wait. When they wake up, the row is taken and their
statement returns nothing, although there is plenty of work. More workers then make the queue
slower. And if the job runs inside the claiming transaction, a long job is a long transaction.

## When to use it

- Two or more workers share a job table in PostgreSQL.
- Jobs must survive a crash of the worker, and be done by somebody else then.
- You want no second system only for a queue.

## Approach

Let a worker pass over rows that somebody else has locked (`SKIP LOCKED`). Find, lock and mark the
job in one statement. The mark is a lease with an end, not a flag: a worker that dies needs no
cleaning up, because its jobs are free again when the lease is over.

## Baseline implementation

[baseline.py](baseline.py) selects the first row `FOR UPDATE` and marks it with a second statement
in the same transaction.

## Optimized implementation

[optimized.py](optimized.py):

- `create_queue` makes the table and an index that holds only jobs that are not done, in claiming
  order.
- `claim` picks up to `limit` jobs in a materialized step, so the choice is made once, and marks
  them in the same statement.
- Every claim counts `attempts` up. `finish_job` succeeds only with the number of the latest claim,
  so a worker that was too slow learns that somebody else has the job now.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import claim, create_queue, finish_job

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    connection.execute("SET search_path = pg_temp")  # only so that this example leaves nothing
    create_queue(connection)
    connection.execute("INSERT INTO job (payload, priority) VALUES ('mail', 5), ('report', 0)")
    for job in claim(connection, lease_seconds=60, limit=10):
        print(job.payload, job.attempt)
        print(finish_job(connection, job))
```

Run the example with `velopt demo database.skip_locked_queue`.

## Benchmark

```bash
velopt bench database.skip_locked_queue --quick
```

Several workers empty the same queue, each on its own connection. Every job must be done exactly
once. `empty_answers` counts claims that returned nothing before all jobs were done. It needs a
server and is skipped without one.

## Time complexity

O(log n + limit + w) for a claim, with `n` open jobs and `w` rows that others are claiming at the
same moment. Done jobs are not in the index and cost nothing.

## Space complexity

One index entry for each open job.

## Trade-offs

- With one worker there is nobody to wait for, and both ways do the same.
- The order is only nearly exact: a worker can get the second job while the first is still being
  claimed.
- Every claim and every end is an `UPDATE`, which leaves dead rows for autovacuum. For many
  thousands of tiny jobs per second, claim several at once or use a real queue.

## Limitations

- **A job can run twice**: a lease that ends too early, or a worker that dies after the work and
  before `finish_job`. Make the work repeatable, or put its writes and `finish_job` in one
  transaction and roll back on `False`.
- `lease_seconds` must be longer than the longest job. Nothing renews it here.
- A job that always crashes comes back for ever. Look at `attempt` and give up at some number.
- Use autocommit. In an open transaction the claim counts only after the commit.
- The server's clock decides about leases, so the workers' clocks do not matter.
- Safe with any number of processes and threads, one connection each.

## Tests

`tests/database/skip_locked_queue` runs against a real server: eight workers on one queue, a locked
row that is passed over, priorities, the limit under different query plans, a lease that ran out, a
late worker, a worker that dies in its claim, and the use of the index.
