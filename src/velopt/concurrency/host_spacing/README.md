# Spacing per host

`concurrency.host_spacing`

## Problem

Polite clients leave a pause between requests. If that pause is one `sleep` for the whole program,
a request to one host waits for the pauses of all the others, and a crawl of many hosts takes as
long as if they were one.

## When to use it

- Requests go to several hosts, accounts, devices or files, and each needs its own pause.
- Tasks or threads work on many of them at the same time.

## Approach

Hand out appointments. Each caller takes the next free moment of its host and moves that host's
next moment on by the gap. The waiting itself needs no lock.

## Baseline implementation

[baseline.py](baseline.py) holds one lock and sleeps inside it until the last request, to whatever
host, is long enough ago.

## Optimized implementation

[optimized.py](optimized.py):

1. `reserve(key)` reads and advances one entry of a table under a short lock.
2. `wait` sleeps until the reserved moment, outside the lock, and checks the clock again in case a
   timer came early.
3. A cancelled wait gives its moment back, unless somebody has already reserved the one after it.
4. When the table has grown, entries whose moment has passed are dropped: a host that is free now
   is the same as one never seen.

## Usage

```python
import asyncio

from velopt.concurrency import PerKeySpacing

spacing = PerKeySpacing(gap=0.02)


async def fetch(host, page):
    await spacing.wait(host)
    return f"{host}/{page}"  # replace with the real request


async def main():
    jobs = [fetch(host, page) for page in range(3) for host in ("one", "two")]
    print(await asyncio.gather(*jobs))


asyncio.run(main())
```

Threads call `spacing.wait_blocking(host)`. A scheduler that has its own timers can use the moment
that `spacing.reserve(host)` returns.

## Benchmark

```bash
velopt bench concurrency.host_spacing --quick
```

Requests to many hosts in simulated time. The same pages are fetched, and the comparison fails if
any host is asked twice within the gap. `simulated_s` is how long the crawl takes.

## Time complexity

O(1) amortised for each request. Tidying costs O(keys), but only after the table has doubled.

## Space complexity

O(keys in use): keys whose gap has not passed yet, or at least 256.

## Trade-offs

- With a single host nothing is gained.
- The total rate is not limited any more: many hosts mean many requests at the same time. Combine
  it with a semaphore if your own side needs a limit.
- It keeps a gap, not a quota. If bursts are allowed, `concurrency.rate_window` uses them.

## Limitations

- The gap is measured between starts here. Delays on the way can move two arrivals closer.
- Waiting callers are not bounded. Hundreds of requests to one host wait for hundreds of gaps.
- A cancelled wait in the middle of a queue leaves its moment unused. The gap is never shortened.
- `ValueError` if `gap` is not positive.
- Safe for threads and for several event loops at once, with a `clock` that all of them share.

## Tests

`tests/concurrency/host_spacing` checks random loads against the gap for each key, that keys do
not hold each other up, cancellation, tidying of the table, and real threads.
