# Yield to the foreground

`concurrency.yield_to_foreground`

## Problem

Bulk work runs beside live traffic: an import, a re-index, nightly reports. A constant number of
workers is always wrong. If it is high, people wait longer whenever they use the service. If it is
low enough not to disturb them, the bulk work crawls along at night while the machine is idle.

## When to use it

- Live calls and bulk work share something: cores, a database, a paid service.
- The live traffic comes in waves with quiet times between them.
- The bulk work consists of many pieces that can begin a little later.

## Approach

Let the live traffic itself set the limit. Many live calls in the last seconds: only a few slots
for background work. None: all of them. Fall at once, rise with a delay.

## Baseline implementation

[baseline.py](baseline.py) is a semaphore with a constant number of slots.

## Optimized implementation

[optimized.py](optimized.py):

1. Live calls are marked with `with limits.foreground():`. They never wait. The limiter counts
   those that are running and those that ended in the last `window` seconds, up to `busy` of them.
2. `allowance()` turns the count into a number between `most` and `floor`. An optional `pressure`
   reading from 0 to 1 can lower it further, for strain that has other causes.
3. A lower number holds at once. A higher one holds only when `settle` seconds have passed since
   the last time the old one was needed. Without that, the number would jump with every call.
4. `floor` is at least 1, so the background work always moves on.
5. Waiting work stands in line. Only its first member looks at the clock now and then, because
   nobody else can tell it that live traffic has stopped.

## Usage

```python
import asyncio

from velopt.concurrency import ForegroundAware

limits = ForegroundAware(most=8, floor=1, busy=10, window=10.0, settle=5.0)


async def handle_request():
    with limits.foreground():
        await asyncio.sleep(0.01)


async def import_file(number):
    async with limits.background():
        await asyncio.sleep(0.01)


async def main():
    await asyncio.gather(handle_request(), *(import_file(number) for number in range(20)))
    print("background slots now:", limits.allowance())


asyncio.run(main())
```

`pressure` can be any function, for example one built on `concurrency.pressure_signal`.

## Benchmark

```bash
velopt bench concurrency.yield_to_foreground --quick
```

Simulated bulk jobs beside waves of live calls, which get slower with each job that runs beside
them. Compare `bulk_done_after_s` and `live_call_ms` with a constant low and a constant high limit.

## Time complexity

O(1) for each live call and each start of background work. While background work waits, one check
every `check_every` seconds, for all of it together.

## Space complexity

O(`busy` + waiting background work).

## Trade-offs

- Live calls that begin during a quiet time meet the background work that has already begun. Keep
  its pieces short, or raise the floor of what is free for live calls with
  `concurrency.reserved_slots`.
- If the live traffic never pauses, this is only a complicated constant.
- `busy` has to be chosen: how many live calls in `window` seconds mean that people are there.

## Limitations

- The limiter knows only live calls that go through `foreground()` in the same process. For others
  use `pressure`.
- `pressure` is called on the event loop, at most once for each look. It must not block.
- A reading of `None` or NaN, or an exception, is neutral: it neither slows the background work nor
  lets more in. Look at `unreadable` to notice that the gauge is broken.
- A cancelled waiter leaves the line. Errors inside a block free the slot and are passed on.
- `ValueError` for limits and times that make no sense.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/yield_to_foreground` checks the number of slots against a hand-made clock, the
floor, the delay before a rise, broken readings, order, cancellation, and that running work is never
counted out.
