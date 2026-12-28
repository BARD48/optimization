# Loops in one owner

`concurrency.loops_apart`

## Problem

Cleanups, reports and pollers are started inside the server process. With four replicas each runs
four times, on the event loops that should answer requests and in the memory of every replica.

## When to use it

- Periodic work that should happen once, not once for each process.
- All candidates can reach one SQLite file (one machine).

`supervised_loops` restarts loops within one process, `leased_jobs` lends single queued jobs and
`bulkheads` separate pools; this chooses the one process that runs the loops.

## Approach

Run the loops in a host that does a round only while it holds a lease with an expiry. Put the host
in a process of its own; during the change-over the old, in-server form takes the same lease, so
both may be deployed at once.

## Baseline implementation

[baseline.py](baseline.py) starts every loop in every process that calls it.

## Optimized implementation

[optimized.py](optimized.py): `SqliteLease.hold` takes or renews the lease in one transaction.
`LoopHost.run` renews it in the background, asks again before every round, runs each loop in its
own task, gives up a loop after `max_failures` failures in a row and releases the lease at the end.

## Usage

```python
import asyncio
import tempfile
from pathlib import Path

from velopt.concurrency import LoopHost, SqliteLease


async def main(folder: str) -> None:
    lease = SqliteLease(Path(folder) / "lease.db", "loops", ttl=30)
    host, stop = LoopHost(lease), asyncio.Event()

    async def cleanup() -> None:
        stop.set()

    host.add("cleanup", 60, cleanup)
    await host.run(stop)
    lease.close()
    assert host.status()["cleanup"].rounds == 1


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(main(folder))
```

The process of its own is an ordinary program that does this and sets `stop` on a termination
signal.

## Benchmark

```bash
velopt bench concurrency.loops_apart --quick
```

Four simulated replicas with two loops, in virtual time: the rounds that run are counted, and the
intervals covered must be the same.

## Time complexity

One short transaction for each round and each renewal.

## Space complexity

One row for each lease.

## Trade-offs

- After a crash the loops pause until the lease expires.
- One owner cannot spread heavy loops over several machines.
- One replica with one loop has nothing to gain.

## Limitations

- A process stalled longer than `ttl` can finish a round after another has taken over: rounds
  should be safe to repeat.
- A busy database file counts as "not mine", so a round is skipped.
- SQLite on a network file system does not lock reliably.
- The clock is the wall clock; a large jump moves the expiry.
- `LoopHost` belongs to one event loop; the database calls are short but blocking.

## Tests

`tests/concurrency/loops_apart` covers the lease with a clock under control, one owner among
hosts, losing the lease, failing loops, stopping and cancelling, and a real child process.
