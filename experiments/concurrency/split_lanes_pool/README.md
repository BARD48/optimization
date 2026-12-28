# Split lanes

`concurrency.split_lanes_pool`

**An experiment, not a recommendation.** At moderate load it makes jobs wait that need not.

## Problem

Long and short jobs share a pool. When many long ones arrive together, they take all the places,
and the short ones wait behind them.

## When to use it

- One class of work regularly fills the whole pool, and another must never wait for it.
- That matters more than using all places. A guarantee is bought here, not speed.
- The share of each class is known and does not change much.

## Approach

Give each class places of its own, which no other class may use.

## Baseline implementation

[baseline.py](baseline.py) is one semaphore for all.

## Optimized implementation

[optimized.py](optimized.py) has a semaphore for each lane. A job waits for its own lane and never
looks at the others.

## Usage

```python
import asyncio

from experiments.concurrency.split_lanes_pool import SplitLanes


async def main():
    lanes = SplitLanes({"short": 6, "long": 2})
    async with lanes.place("long"):
        await asyncio.sleep(0.001)
    print("done")


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.split_lanes_pool --quick
```

Short and long jobs arrive at random moments and keep a good half of eight places busy. The
results are the same. Compare the mean wait of each class and of all jobs together: the short ones
wait about as long as before, and the long ones much longer.

## Time complexity

O(1) for each job.

## Space complexity

O(lanes + waiting jobs).

## Trade-offs

**Why it is not recommended:** a place that is free in one lane does not help a job that waits in
another. With a shared pool nobody waits as long as any place is free. Divided, each lane is a
small pool of its own, and small pools have longer queues at the same load. Unless the pool is
often full, the protected class gains next to nothing, because it hardly waited before; it can even
wait longer, because it now has fewer places. The other class waits much longer. The numbers also
have to be set again whenever the mixture changes.

What helps instead: keep one pool and reserve a few places for the class that must not wait, so
that the rest stays shared (`concurrency.reserved_slots`), or limit only the class that floods it.

Under constant overload from one class, the division does protect the other. That is the one case
for it.

## Limitations

- An unknown lane, a lane without a place, or no lane at all raises `ValueError`.
- The division is fixed. There is no lending and no resizing.
- A cancelled wait takes no place.
- For one event loop. It is not thread-safe.

## Tests

`tests/experiments/concurrency/split_lanes_pool` checks the limit of each lane, that lanes do not
disturb and do not help each other, the order, errors and cancellation.
