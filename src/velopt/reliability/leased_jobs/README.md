# Leased jobs

`reliability.leased_jobs`

## Problem

Background work waits in a queue in memory. If the process is killed, the waiting jobs are gone, and
so is the job a worker had in its hands. If the job is put back by hand while the first worker is
only slow, it is finished twice.

## When to use it

- Jobs must not be lost by a crash or a restart, and one machine is enough.
- You do not want to run a separate broker.

## Approach

Keep each job as a row. Taking a job lends it to a worker for a limited time and gives the worker a
token. The worker extends the loan while it works. If it dies, the loan runs out and the job is lent
to another worker. Only the holder of the current token can finish the job.

## Baseline implementation

[baseline.py](baseline.py) is a queue in memory with the same operations.

## Optimized implementation

[optimized.py](optimized.py) uses one SQLite table:

1. Every operation is one transaction that takes the write lock at its start, so two workers never
   get the same row.
2. `take` first ends the loans that ran out: the job becomes ready again and its stall counter goes
   up. Then it lends the job that is due longest, with a new random token.
3. `heartbeat`, `finish` and `fail` change the row only where id and token match. If no row matches,
   the worker gets `LeaseLost`.
4. The file uses a write-ahead log, so that a commit needs a single flush to the disk.
5. `fail` counts a failure and lets the job rest, twice as long after each one. A permanent failure,
   too many failures or too many stalls end it. Failures and stalls are counted apart: the first
   say that the work does not succeed, the second that it takes its worker down.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import JobStore

with tempfile.TemporaryDirectory() as folder:
    with JobStore(Path(folder) / "jobs.db", lease=60) as store:
        store.put({"number": 21})
        while job := store.take():
            try:
                result = job.payload["number"] * 2
                store.heartbeat(job)  # in long work, several times per lease
            except (KeyError, TypeError) as error:
                store.fail(job, repr(error), permanent=True)
            else:
                store.finish(job, result)
        print(store.status(1))
```

A worker that finds nothing sleeps a moment and asks again. Run the example with
`velopt demo reliability.leased_jobs`.

## Benchmark

```bash
velopt bench reliability.leased_jobs --quick
```

One worker in eight dies during its job, and the service restarts once. Whatever the queue in
memory finishes must also be finished by the leased rows, with the same result. The figure to look
at is `finished` out of `jobs`. The time shows the price: several transactions on the disk per job.

## Time complexity

O(log n) per operation for n stored jobs, through an index on state and due time.

## Space complexity

O(n) on the disk. Call `purge` regularly, or ended jobs stay for ever.

## Trade-offs

- A queue in memory is much faster. For work that may be lost, or that takes less time than a write
  to the disk, use one.
- SQLite allows one writer at a time. That is enough for jobs that take noticeable time. For many
  short jobs or several machines, use the same design on a database server.
- A short lease finds dead workers sooner and needs more heartbeats. A few heartbeats per lease are
  a good start.

## Limitations

- **At least once, not exactly once.** A worker can die after its work and before `finish`. Make
  the effect of a job repeatable, for example with `reliability.idempotent_effects`.
- Payloads and results are JSON. `TypeError` is raised for what JSON cannot hold, before anything
  is stored.
- `LeaseLost` is raised for a loan that ended. A worker whose loan ran out but whose job nobody has
  taken yet may still finish it.
- Loans are measured with the wall clock. If it jumps, jobs return early or late.
- A `JobStore` can be shared by threads. The calls block for the length of a disk write, so call
  them through `asyncio.to_thread` in a coroutine. The file must be on a local disk; beside it, SQLite
  keeps two more files whose names end in `-wal` and `-shm`.

## Tests

`tests/reliability/leased_jobs` kills a real worker process and gets its job back, refuses the late
worker, counts stalls and failures apart, checks the resting times, permanent failures and purging,
reopens the file, and lets several stores empty one file at the same time without a job done twice.
