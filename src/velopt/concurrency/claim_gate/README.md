# Claim gate

`concurrency.claim_gate`

## Problem

Workers claim jobs from a shared table or queue, prepare them, and pass them on to a slower stage:
a processor pool, a device, another service. While that stage is full they go on claiming. The
prepared jobs pile up. They use memory, their claims run out before anybody has looked at them, and
other workers that have time cannot get them.

## When to use it

- A job is claimed in one place and really done in another.
- The size of the backlog in front of the next stage can be asked for.
- Claimed jobs are lost to others: there is a lease, a lock, or a limit for each worker.

## Approach

Ask the next stage first. Stop claiming at a high mark and go on at a low one. The jobs that are not
claimed stay where everybody can see them.

## Baseline implementation

[baseline.py](baseline.py) is always open.

## Optimized implementation

[optimized.py](optimized.py):

1. `await gate.ready()` stands in front of each claim. It reads the backlog.
2. At `high` the gate closes. It opens again when the backlog has fallen to `low`. With one mark
   only, every job that leaves would let exactly one in, and the claimers would never get to work
   in larger portions.
3. While it is closed, one claimer looks every `check_every` seconds and the others stand in line
   behind it. If the next stage is in the same process, it calls `gate.changed()`, and nobody has
   to wait for the next look.
4. If the backlog is not known, nothing is claimed.

## Usage

```python
import asyncio

from velopt.concurrency import BacklogGate


async def main():
    prepared, jobs = asyncio.Queue(), iter(range(10))
    gate = BacklogGate(prepared.qsize, high=4, low=2)

    async def claimer():
        while True:
            await gate.ready()
            job = next(jobs, None)  # claim it: a query, a message
            if job is None:
                break
            await prepared.put(job * job)

    async def slow_stage():
        for _ in range(10):
            result = await prepared.get()
            gate.changed()
            await asyncio.sleep(0.001)
            print(result, end=" ")

    await asyncio.gather(claimer(), slow_stage())


asyncio.run(main())
```

`backlog` may also be a coroutine function, for example one that counts rows.

## Benchmark

```bash
velopt bench concurrency.claim_gate --quick
```

Simulated claimers in front of a slow stage. A claim that is too old when its job is taken has to be
made again. All jobs are done in both variants. `prepared` counts the preparations, `most_waiting`
the longest queue.

## Time complexity

One look at the backlog for each claim. While the gate is closed, one look every `check_every`
seconds for all claimers together.

## Space complexity

O(1), and one entry for each waiting claimer.

## Trade-offs

- If the backlog has to be fetched over a network, each claim gets slower. If jobs are tiny, claim
  several at once and ask once.
- If `low` is too small, the next stage may run out of work before the claimers have prepared more.
- When the preparation is the slow part, the backlog never fills and the gate does nothing.
- Within one process, a bounded queue does the same if the claim itself comes after waiting for a
  free place.

## Limitations

- Every claimer that has passed may add one job. The backlog can exceed `high` by the number of
  claimers, in all processes together, less one.
- An unknown backlog keeps the gate closed for as long as it lasts, which stops the claimers. Watch
  `error`; it holds the last exception of `backlog`.
- `backlog` has no time limit here. Give it one if it can hang.
- `ready` returns nothing and holds nothing. A cancelled claimer leaves the line.
- `ValueError` unless `0 <= low < high` and `check_every` is positive.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/claim_gate` checks both marks, the bound with several claimers, an unknown
backlog, the number of looks while it is closed, waking up without delay, order and cancellation.
