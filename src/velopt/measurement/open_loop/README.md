# Open-loop load

`measurement.open_loop`

## Problem

A load script sends a request, waits for the answer, and sends the next one. When the server stands
still for a minute, the script stands still with it. The report shows one slow request, although in
real life everybody who came during that minute would have waited. This is known as coordinated
omission.

## When to use it

- You want to know the latencies that users see at a given rate of arrival.
- You look for the rate at which a service starts to queue.
- A load test looks better than the system does for its users.

## Approach

Decide in advance when each request is due, and start it then, whatever happened to the others.
Count its latency from the due time, not from the time it was sent.

## Baseline implementation

[baseline.py](baseline.py) sends the next request after the last answer and measures from sending to
answer.

## Optimized implementation

[optimized.py](optimized.py):

1. `run_open_loop` starts request n at `n / rate` seconds as a task of its own.
2. `max_in_flight` protects the generator. A request that has to wait for a place is late, and the
   wait is part of its latency.
3. Failures are counted by type and have no latency, since fast errors would improve the figures.
4. `latest_start` tells how late the generator itself was. If it is large, the generator is the
   bottleneck.
5. `run_closed_loop` does the opposite on purpose, for throughput tests and batch jobs, with the
   same result type.

## Usage

```python
import asyncio

from velopt.measurement import run_open_loop

free = asyncio.Semaphore(4)  # stands in for a service with four workers


async def send(number):
    async with free:
        await asyncio.sleep(0.005)


async def main():
    result = await run_open_loop(send, rate=200, requests=40)
    print("answered:", len(result.latencies), "errors:", result.errors)
    print("p50:", result.quantile(0.5), "p99:", result.quantile(0.99))
    print("generator late by at most", result.latest_start)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench measurement.open_loop --quick
```

A simulated server answers in one second and stands still once. Without the stall both ways must
measure that second. `p99_s` and `worst_s` are what each reports with the stall. The time is
simulated; the run time only shows the bookkeeping.

## Time complexity

O(requests), plus sorting for each quantile.

## Space complexity

O(requests): one number for each success. For very long runs, feed a
`measurement.mergeable_histogram` from `send` instead.

## Trade-offs

- Above the capacity of the server the queue grows for as long as the test runs, and so do the
  latencies. That is the truth about that rate, and not a figure to compare versions with.
- To find the highest throughput, or for jobs that really wait for each other, use the closed loop.
- Requests come at even distances. Real arrivals cluster, which is harder on the server.

## Limitations

- One process and one event loop generate the load. Watch `latest_start` and `most_in_flight`.
- Timers of the event loop are coarse on some systems, so starts are late by up to one step of them.
- `send` needs a timeout of its own; a request that never ends keeps the run from ending.
- An exception derived from `Exception` counts as a failure. Cancellation ends all open requests and
  passes through.
- `ValueError` for a rate that is not positive or counts below 1. Not thread-safe.

## Tests

`tests/measurement/open_loop` runs on simulated time: the schedule, a server that stalls, the limit
of open requests, errors, cancellation without leftover tasks, quantiles, and the closed loop.
