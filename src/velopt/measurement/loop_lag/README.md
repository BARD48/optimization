# Event loop lag probe

`measurement.loop_lag`

## Problem

One coroutine computes or makes a blocking call, and everything else in the event loop stands still.
Request times hardly show it: most requests are fine, the mean stays low, and the ones that waited
look like slow requests of their own.

## When to use it

- An `asyncio` service has unexplained slow requests now and then.
- You want an alarm on "the loop is blocked", which is a fault of the service itself and not of what
  it calls.
- You check in a test that a change did not bring blocking work into the loop.

## Approach

Ask the loop for a callback at a known moment, again and again. The time between the moment it was
due and the moment it ran is how long the loop was busy with something else.

## Baseline implementation

[baseline.py](baseline.py) times each request and offers the mean.

## Optimized implementation

[optimized.py](optimized.py):

1. Schedules one timer with `call_later` and notes when it is due.
2. When it runs, puts the lateness into a histogram with fixed bounds, and keeps the largest value
   and the sum.
3. Only then schedules the next one, so a long stall gives one late beat and never a burst.
4. `stop` cancels the timer. If the timer was already due by then, that lateness is counted too.

## Usage

```python
import asyncio
import time

from velopt.measurement import LoopLagProbe


async def main():
    async with LoopLagProbe(interval=0.01) as probe:
        await asyncio.sleep(0.05)
        time.sleep(0.1)  # blocks the loop
        await asyncio.sleep(0.05)
    seen = probe.summary()
    print("beats:", seen.beats, "worst:", seen.worst, "mean:", seen.mean)


asyncio.run(main())
```

In a service, call `probe.start()` when the loop runs and read `probe.summary()` in the metrics
endpoint.

## Benchmark

```bash
velopt bench measurement.loop_lag --quick
```

Both variants serve the same requests, one of which blocks for a known time. `shown_ms` is the
figure that each way reports, next to `stall_ms`. The run time shows that the probe costs little.

## Time complexity

O(log(bounds)) for each beat, independent of the number of requests.

## Space complexity

O(bounds). Nothing is kept for a single beat.

## Trade-offs

- It says *that* the loop stood still and for how long, not *where*. `measurement.stall_sampler`
  names the function.
- A stall shorter than `interval` can fall between two beats. A shorter interval sees more and wakes
  the process more often.
- In a service with one request at a time, the request times say the same.

## Limitations

- The lateness includes what the system's timers add. Where these are coarse, an idle loop shows
  up to one timer step.
- A busy machine makes the loop late as well: the probe cannot tell a blocked loop from a process
  that got no processor.
- The probe belongs to one loop and is not thread-safe. `start` needs a running loop
  (`RuntimeError`), and refuses to run twice.
- A stall is seen from the moment the next beat was due, so up to one `interval` of it is missing.
- `ValueError` for an interval that is not positive or bounds that do not increase.

## Tests

`tests/measurement/loop_lag` drives the probe with a clock and a loop of its own to check every
figure exactly, finds a known stall in a real loop, and checks that nothing is scheduled after it
was stopped, by hand, by an exception or by cancellation.
