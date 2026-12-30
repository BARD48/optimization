# Capacity from a backlog

`measurement.backlog_drain`

## Problem

The capacity of a queue consumer is estimated from live traffic, where the arrival rate hides it, or
from total time over a test run, which includes start-up and the thin end when the last jobs keep
only some workers busy.

## When to use it

- A consumer takes jobs from a queue, and you want to know how many it can do.
- The queue can be filled while the consumer is stopped.
- Two versions or two settings of the consumer are compared.

## Approach

Stop the consumer, fill the backlog, start it and record when each job ends. Take the rate between
an early and a late share of the completions, so that ramp-up and tail are left out.

## Baseline implementation

[baseline.py](baseline.py) divides the number of jobs by the time of the run.

## Optimized implementation

[optimized.py](optimized.py):

1. A job counts once, at its first successful end. Failed and repeated attempts are counted apart.
2. The rate is the completions after the early mark up to the late mark, over the time between.
   Jobs that end at the same instant are never split.
3. Enough jobs are required: at least 30 and ten for each worker, with as many completions outside
   each mark as there are workers. Fewer are refused.
4. If the queue was empty before the late mark, the run is refused.
5. For the interval the window is cut into segments of equal job count, and the segments are drawn
   again with replacement (block bootstrap).
6. The second half of the window is divided by the first. A consumer that slows down or speeds up
   is reported as not steady.
7. `drain_backlog` runs such a drain for an asyncio handler, in a random order with a fixed seed.

## Usage

```python
import asyncio

from velopt.measurement import drain_backlog, drain_rate


async def handle(seconds: float) -> None:
    await asyncio.sleep(seconds)


async def main() -> None:
    drain = await drain_backlog([0.001] * 400, handle, workers=4, timeout=60)
    found = drain_rate(drain.completions, workers=4, dry_at=drain.dry_at)
    print(found.rate, found.interval, found.drift, found.steady)


asyncio.run(main())
```

For a consumer that is a program of its own, fill its queue, start it, and give `drain_rate` the
completion times from its log or its database as `Completion(job, at, ok)`, with the number of jobs
it works on at once. Fill more jobs than the window needs, and pass `dry_at` if the queue can run
empty. If the order of the queue cannot be drawn at random, fill it in repeated blocks that each
hold the usual mix.

## Benchmark

```bash
velopt bench measurement.backlog_drain --quick
```

Simulated workers with a start-up delay and a slower first job, whose capacity is known.
`error_pct` is the distance of each estimate from it. `large` is a very long run: start and end
are a small part of it, and dividing by the total time is enough.

## Time complexity

O(n log n) for n completions, plus O(resamples × segments).

## Space complexity

O(n + resamples).

## Trade-offs

- A fifth of the jobs is thrown away, and the run needs a consumer that can be stopped.
- A very long run makes start and end small; then the simple division gives nearly the same.
- The result is the capacity for this mix of jobs, with all workers busy. It says nothing about
  latency: see `measurement.open_loop`. For capacity from how long a slot is held, without a load
  test, see `measurement.slot_time_capacity`.

## Limitations

- Capacity under a backlog can differ from that under traffic: batches are fuller, caches warmer,
  and polling waits vanish.
- The interval covers the mix and order of this run only, and with few segments it is too narrow.
  Jobs that are longer than a segment make it unreliable; run longer.
- The drift check looks at two halves. A dip in the middle of one can pass it; look at
  `segment_rates`. With very uneven jobs it can report drift where there is none.
- The marks are shares of the jobs. A warm-up that lasts longer than the early share is not left
  out: raise `low`.
- Times need a clock that is finer than a segment and does not jump.
- `drain_backlog` runs the handler in one event loop; it is a model of your consumer, not your
  consumer.

## Tests

`tests/measurement/backlog_drain` checks against simulated workers of known capacity, waves of
equal times, failures and repeats, slowing consumers, every refusal, and the asyncio helper on
simulated time with errors, a timeout and cancellation.
