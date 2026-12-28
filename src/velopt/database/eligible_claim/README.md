# Claim only what can start

`database.eligible_claim`

## Problem

Every job needs a place at some resource: a printer, a licence, a customer's quota. A worker claims
the longest waiting job, finds its resource full and puts the job back, only to meet the same job at
the next round. Each of these rounds writes twice, uses up one of the job's attempts, and keeps the
worker from jobs that could start.

## When to use it

- Jobs share one queue but need different resources with limited room.
- The room can be read from the same database, for example as the number of running jobs.

## Approach

Make "its resource has a free place" part of the claim's condition. The statement that marks the job
is the one that counts the places, so nothing can change in between.

## Baseline implementation

[baseline.py](baseline.py) claims, looks, gives back and goes on to the next job in the queue.

## Optimized implementation

[optimized.py](optimized.py) is one `UPDATE ... RETURNING`. For each resource whose running jobs are
fewer than its capacity it looks up the oldest waiting job in an index, and takes the oldest of
those. A job that cannot start is never touched.

## Usage

```python
import sqlite3

from velopt.database import claim_if_free, create_resource_queue, end_resource_job

connection = sqlite3.connect(":memory:")
create_resource_queue(connection)
with connection:
    connection.execute("INSERT INTO shared_resource VALUES ('printer', 1), ('plotter', 1)")
    connection.executemany(
        "INSERT INTO resource_job (resource_name, payload) VALUES (?, ?)",
        [("printer", "letter"), ("printer", "invoice"), ("plotter", "map")],
    )
letter = claim_if_free(connection)
print(letter)
print(claim_if_free(connection))  # the map: the printer is taken
print(claim_if_free(connection))  # None: nothing can start
end_resource_job(connection, letter)
print(claim_if_free(connection))  # the invoice, at its first attempt
connection.close()
```

## Benchmark

```bash
velopt bench database.eligible_claim --quick
```

Twenty jobs are started and ended while older ones wait for a full resource. Both ways must start
the same jobs in the same order. Reported are the attempts used up by jobs that never ran, and the
rows written.

## Time complexity

O(resources × log jobs + running jobs) for a claim, against O(waiting jobs of full resources in
front), with two writes for each of them.

## Space complexity

One index entry for each job that waits or runs.

## Trade-offs

- With thousands of resources, visiting each of them for a claim is the larger cost. Then keep a
  counter of free places on the resource, and index the resources that have any.
- If resources are hardly ever full, the baseline seldom has to give anything back.
- Counting the running jobs costs more the larger the capacities are.

## Limitations

- Capacity is held as long as a job is `running`. If a worker dies, its job keeps the place until
  something ends it: add a lease (`database.skip_locked_queue`) or a sweep.
- A job for a resource that is not in `shared_resource` never starts. The foreign key prevents that
  if `PRAGMA foreign_keys` is on.
- Both functions commit, unless they are called inside a transaction; then the place is taken for
  others only after the commit, and SQLite keeps other writers out until then.
- One connection per thread. A claim that waits longer than the connection's timeout for the write
  lock raises `sqlite3.OperationalError`. SQLite 3.35 or newer, for `RETURNING`.
- In PostgreSQL two claims could count the same free place at the same time. Lock the row of the
  resource (`FOR UPDATE SKIP LOCKED`) in the same statement before counting.

## Tests

`tests/database/eligible_claim` compares the jobs started with the baseline over random
capacities and endings; lets eight threads compete and checks after every claim that no capacity is
exceeded; and checks that attempts are not used up, that a resource that reopens is served by age,
and that a stale worker cannot end a job that was started again.
