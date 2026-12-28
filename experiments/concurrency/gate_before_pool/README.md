# Gate before the pool

`concurrency.gate_before_pool`

**An experiment, not a recommendation.** It is safe, and it does not make anybody wait less.

## Problem

Many tasks wait for a connection from a pool with a few places. The pool's statistics show long
waits, or its wait timeout strikes, and a queue of one's own in front of the pool looks like a
remedy.

## When to use it

Hardly ever for speed. A gate has a point only if it does something that the pool cannot:

- the pool has no queue and raises an error when it is empty;
- its wait timeout cannot be changed and is too short for the bursts;
- tasks need an order of their own, such as a priority. Then the order is the gain, not the gate.

## Approach

Let only as many tasks reach the pool as it has places, and let the rest wait at a semaphore.

## Baseline implementation

[baseline.py](baseline.py) waits in the pool.

## Optimized implementation

[optimized.py](optimized.py):

1. Takes a place at the gate, then a resource from the pool.
2. Gives both back in the opposite order, also after an error or a cancellation.
3. Adds up the time that was spent at each of the two.

## Usage

```python
import asyncio

from experiments.concurrency.gate_before_pool import GatedPool


async def main():
    connections = asyncio.Queue()
    connections.put_nowait("the only connection")
    pool = GatedPool(connections.get, connections.put_nowait, places=1)

    async def query():
        async with pool.lease():
            await asyncio.sleep(0.005)

    await asyncio.gather(query(), query(), query())
    print(pool.waits.pool <= pool.waits.gate)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.gate_before_pool --quick
```

Bursts of queries for five connections in simulated time. `gate_wait_s` and `pool_wait_s` show
that the wait has moved; `total_wait_s` and `simulated_s` show that it has not become shorter.

## Time complexity

O(1) more for each lease.

## Space complexity

O(waiting tasks), as before; they only stand in another queue.

## Trade-offs

**Why it is not recommended:** the number of connections decides how much work is done at a time,
and the gate does not change it. Every task waits as long as before, a little longer for the
second queue. The pool's own figures look better afterwards, because it does not see the wait any
more. That hides the shortage instead of ending it.

What helps instead: shorter transactions, no work of another kind while a connection is held, more
places if the database can bear them, or fewer requests let in at all (`concurrency.waiting_room`).

## Limitations

- A gate that is smaller than the pool leaves connections idle. One that is larger moves only a
  part of the wait.
- Whoever takes a connection past the gate makes its count wrong.
- `release` is a plain function here. If yours is asynchronous, see
  `concurrency.shielded_acquire`.
- `ValueError` for `places` below 1.
- For one event loop. It is not thread-safe.

## Tests

`tests/experiments/concurrency/gate_before_pool` checks that the order and the total wait are those
of the pool alone, that the wait moves to the gate, and errors and cancellation at every stage.
