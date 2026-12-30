# Graceful shutdown

`reliability.graceful_shutdown`

## Problem

On a stop signal a service closes its parts one after the other. Requests that still run are cut
off. If one step raises, the remaining steps never happen. If one step hangs, the process is killed
from outside before the others had their turn, and buffered data is lost.

## When to use it

- An `asyncio` service that is stopped by a service manager or container runtime, which waits for a
  fixed time and then kills it.
- There is something to finish or to flush: requests, a queue, metrics, a pool.

## Approach

Split the stop into phases and give all of them one time budget that starts with the first signal:
report "not ready", keep working while load balancers notice, finish running work, then close step
by step. Isolate the steps from each other and limit each one.

## Baseline implementation

[baseline.py](baseline.py) awaits one close function after the other.

## Optimized implementation

[optimized.py](optimized.py):

1. `request` sets the deadline: now plus the budget. `ready` is false from this moment.
2. For `drain_delay` seconds new work is still accepted, because traffic still arrives.
3. After that `work()` refuses with `Stopping`, and running work gets all the time that is not
   promised to the closing steps. What is still running then is cancelled and counted.
4. The steps run in the order they were added. Each ends as `done`, `failed`, `timed out`,
   `interrupted` or `skipped`, and the next one starts in every case. `add` refuses a step if the
   limits together would exceed the budget, so an early step cannot use up the time of a later one.
5. A second request ends all waiting: the current step is interrupted, the rest is skipped.

## Usage

```python
import asyncio
from velopt.reliability import Shutdown


async def main():
    shutdown = Shutdown(budget=25, drain_delay=0.1)

    async def flush():
        print("flushed")

    shutdown.add("flush", flush, timeout=5)
    with shutdown.listen():  # SIGTERM and SIGINT
        # start the server here; run each request inside "with shutdown.work():"
        shutdown.request()  # stands for the signal in this snippet
        await shutdown.wait()
        report = await shutdown.run()
    print(report.clean, [step.outcome for step in report.steps])


asyncio.run(main())
```

Run the example with `velopt demo reliability.graceful_shutdown`.

## Benchmark

```bash
velopt bench reliability.graceful_shutdown --quick
```

Both variants perform the same stops; some have a failing step and some a step that hangs. A step
counts only if it ended before the process would have been killed. Everything the usual way closed
in time must also be closed in time by the phases. The figure to look at is `closed_in_time`. The
event loop has a virtual clock, so the wall time shows only the cost of the bookkeeping.

## Time complexity

O(s + w) for s steps and w pieces of running work, apart from the waiting itself.

## Space complexity

O(s + w).

## Trade-offs

- A healthy stop is not faster; `drain_delay` even makes it longer. Set it to zero if nothing
  routes traffic by a readiness probe.
- Steps run one after the other, because later ones often depend on earlier ones. Independent steps
  can share one entry that runs them with `asyncio.gather`.

## Limitations

- A sign of life of the process (a heartbeat, a renewed lease) must go on while running work drains
  and must stop last: add its stop as the last step. Stopped with the signal, a long drain is taken
  for a dead process and its jobs run a second time.
- Time limits rely on cancellation. A step that ignores its cancellation is left behind and
  reported as `timed out`, but `asyncio.run` waits for it afterwards. A step that blocks the event
  loop cannot be limited at all: use `asyncio.to_thread` for it.
- Do not call `run` from inside `work()`; it would wait for itself.
- One event loop, not thread-safe. `listen` works only in the main thread. On Windows, services
  are not stopped by `SIGTERM`; only Ctrl+C arrives there as a signal.
- `run` never raises the error of a step; read the report. It raises `RuntimeError` when called
  twice. If `run` itself is cancelled, the remaining steps do not happen.
- `ValueError` is raised for a budget that is not positive, a delay longer than the budget and
  limits that do not fit.

## Tests

`tests/reliability/graceful_shutdown` runs all phases on a virtual clock: the order of phases,
failing, hanging and stubborn steps, the reserve for closing steps, the second signal in each phase,
and random stops that must stay within the budget. One short stop uses the real clock, and one uses
real signals.
