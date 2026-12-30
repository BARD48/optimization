# Own lease recovery

`reliability.own_lease_recovery`

## Problem

A worker takes a job under a lease and is killed. It is back within seconds, but the job is not: the
lease protects it from everybody until it runs out, also from the worker that held it. With long
leases a quick restart leaves work lying around for many minutes.

## When to use it

- Workers are restarted often, by deployments, crashes or a memory limit.
- Leases are long, because jobs are long or heartbeats rare.
- A worker has a name that stays the same over a restart, such as its number in a replica group.

## Approach

A lease is needed because nobody can tell a dead worker from a slow one. The worker itself can. Let
every start of a worker draw a higher incarnation number. The start of number 5 proves that number 4
is over, so its jobs can be freed in the same transaction. Whatever number 4 still tries to write is
refused, because its number is not the current one.

## Baseline implementation

[baseline.py](baseline.py) lends each job with a random token. The token stops late writers, but
after a restart nobody can tell whose token it was, so the job waits for the end of its lease.

## Optimized implementation

[optimized.py](optimized.py) keeps workers and jobs in two SQLite tables:

1. `start(name)` raises the worker's number and frees all jobs that lower numbers of the same name
   hold. Both happen in one transaction. Other names are not looked at.
2. `take` notes name and number at the job and counts the attempt.
3. `finish`, `heartbeat` and `give_back` first check that the number is still the current one of
   that name (`Superseded` otherwise), then that this very loan still holds (`NotHeld` otherwise).
4. Freeing a job never lowers its attempts. A job that kills its worker at every start ends as
   `failed` after `max_attempts` loans.
5. Leases still end as usual, so the jobs of a worker that never returns are not lost.

The numbers come from the database. No clock is needed to tell an older life from a newer one.

## Usage

```python
from velopt.reliability import OwnedJobs, Superseded

with OwnedJobs(":memory:", lease=600) as jobs:  # a file, in a real service
    jobs.put({"page": 1})
    worker, freed = jobs.start("worker-0")  # once, when the process starts
    lost = jobs.take(worker)

    worker, freed = jobs.start("worker-0")  # the process was restarted
    job = jobs.take(worker)
    print(freed, job.payload, "attempt", job.attempts)
    jobs.finish(job, "ok")
    try:
        jobs.finish(lost, "too late")
    except Superseded as error:
        print("refused:", error)
```

Run the example with `velopt demo reliability.own_lease_recovery`.

## Benchmark

```bash
velopt bench reliability.own_lease_recovery --quick
```

One worker empties a queue and is killed at every tenth job. Both variants must finish the same jobs
with the same results. The figure to look at is `stood_still_s`: how long the worker had nothing to
do because all that was left was lent to its own former lives. That time is simulated.

## Time complexity

`start` is O(n) in the number of jobs that are running at that moment. `take` is O(log n) plus the
same look at running jobs, whose leases may be over.

## Space complexity

One row per job and one per worker name.

## Trade-offs

- The name must be right. If names change with every start, nothing is recovered early, and one row
  per name stays in the table.
- With short leases there is little to win; a random token is simpler.
- Every operation makes one more lookup, that of the current number.

## Limitations

- **Two running processes with one name:** the older one loses. Its jobs are given away, although it
  is alive, and each further call raises `Superseded`. It should stop then. Nothing is stored twice,
  but the work it was doing is done again.
- The older process learns this only when it calls. Effects outside the queue are not undone, so
  they must be repeatable.
- `start` is for the start of a process. Calling it for every thread of a worker makes them
  supersede each other; let them share one identity.
- Payloads and results are JSON (`TypeError` otherwise). Finished jobs stay in the table. SQLite 3.35
  or newer is needed.
- An `OwnedJobs` can be shared by threads. Calls block for the length of a disk write, so use
  `asyncio.to_thread` in a coroutine. The file must be on a local disk.

## Tests

`tests/reliability/own_lease_recovery` kills a real process twice and lets the third life finish its
job, refuses each kind of write from a former life, leaves other workers alone, counts attempts over
all lives, and starts one name many times at the same moment.
