# Hedged request

`concurrency.hedged_request`

**An experiment, not a recommendation.** It works as described, but it helps only under a condition
that often does not hold.

## Problem

Most requests to a service are quick, and a few take very long. A caller that needs many of them
is as slow as the slowest.

## When to use it

- The delays are independent: the second request goes to another server, or the slowness is that
  of one connection or one worker.
- Requests only read, or can be repeated without harm.
- The other side can bear the additional load.

Check the first point with real measurements before you use it.

## Approach

If there is no answer after a time in which most requests are done, send the same request again
and take the answer that comes first.

## Baseline implementation

[baseline.py](baseline.py) sends one request and waits.

## Optimized implementation

[optimized.py](optimized.py):

1. Sends the first request and waits up to `delay` seconds for it.
2. Sends the second one if the first is still running, and waits for either.
3. Takes the first success. An error counts only when both have failed.
4. Cancels the loser, waits for its cleanup, and looks at its error.

## Usage

```python
import asyncio

from experiments.concurrency.hedged_request import hedged_request


async def read_replica():
    await asyncio.sleep(0.005)
    return "row"


print(asyncio.run(hedged_request(read_replica, delay=0.05)))
```

A usual `delay` is the time in which nineteen of twenty requests are answered.

## Benchmark

```bash
velopt bench concurrency.hedged_request --quick
```

A simulated service stands still now and then, for all requests at once. The answers are the same.
`p99_s` shows that the slow requests stay slow, `sent` what was sent in addition.

## Time complexity

One request more for each one that is later than `delay`.

## Space complexity

O(1): two tasks.

## Trade-offs

**Why it is not recommended:** a second request helps only if it does not wait for the same thing
as the first. In many systems it does: both go to the same database, the same rate limit, the same
full queue, the same paused process. Then the answer comes no earlier, and the additional requests
arrive just when the service has the least room for them. The benchmark shows this case, and there
is no gain in it.

The example shows the other case, one slow server among several, in which it does help.

Often better: a timeout with a limited number of retries, a limit that adapts to the load
(`concurrency.adaptive_limit`), or removing the cause of the stall.

## Limitations

- `send` may run twice to the end on the other side. Never use it for payments, messages or other
  effects.
- An error of the first request before `delay` is raised at once and starts no second one.
- The loser is cancelled here; the server may go on working on it.
- `ValueError` for a negative `delay`.
- For one event loop. Independent calls can run at the same time.

## Tests

`tests/experiments/concurrency/hedged_request` covers both winners, errors in each order, the case
without a second request, cancellation, and that no task is left.
