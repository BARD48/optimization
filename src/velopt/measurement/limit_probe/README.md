# Probe the limits of a service

`measurement.limit_probe`

## Problem

A service refuses calls when there are too many, and says little about the rule. Is it a number of
calls at the same time, or a number per minute? For you, or for all your keys together? Does the
wait that it states hold? People guess, and build a client that is slower than it could be, or is
refused all day.

## When to use it

- You own the service, run a copy of it, or have its owner's permission.
- The limit decides how your client is built: a semaphore for parallel calls, a window for a rate.
- A limit was configured and you want to see that it does what it should.

## Approach

Raise the load in steps, with a quiet window before each, until the first refusal. Then find out
what kind it was: as many calls as had passed are sent once more, right away. A limit on parallel
calls lets them through, because the places are free again. A limit per window does not.

## Baseline implementation

[baseline.py](baseline.py) sends 1, 2, 4 ... calls at once, without pauses, and takes the number that
passed at the first refusal for the limit.

## Optimized implementation

[optimized.py](optimized.py):

1. A target that is not a loopback address is refused, unless `allow_remote=True` says that it may be
   probed. The checked target is handed to `call`.
2. Steps of 1, 2, 4 ... `max_parallel` calls at once, each after `quiet` seconds without a call.
3. After a refusal: the second burst as above. If all of it passes, a row of calls after a quiet
   window confirms that their number was not the reason.
4. If no burst is refused: rows of twice as many calls each, up to `max_window`.
5. A limit per window is measured twice, and the smaller number counts. A row that begins at the end
   of a fixed window runs on into the next one, and passes more than the limit.
6. Right after a refusal, one call with a second key shows whether each key has its own limit.
7. One call in the middle of the stated wait and one at its end show whether the wait is true.
8. Before each step its calls are compared with what is left of `budget`.

## Usage

```python
import asyncio

from velopt.measurement import Reply, probe_limits

running = 0


async def call(target: str, key: str) -> Reply:
    """Stands for a request: turn status 429 into a refusal, and let other errors rise."""
    global running
    if running >= 3:
        return Reply(accepted=False)
    running += 1
    await asyncio.sleep(0)  # here the request would be made
    running -= 1
    return Reply(accepted=True)


report = asyncio.run(probe_limits(call, "http://127.0.0.1:8000/", quiet=0.05, budget=200))
print(report.kind, report.limit)  # parallel 3
```

For a limit per minute keep `quiet=60`, or more if the service counts in longer windows.

## Benchmark

```bash
velopt bench measurement.limit_probe --quick
```

Simulated services with known limits are probed in simulated time. `wrong` counts those whose kind of
limit or size was not recognised, `calls` what each way has sent.

## Time complexity

O(log `max_parallel` + log `max_window`) steps, each after a pause of `quiet` seconds. The pauses decide
how long it takes: minutes for a limit per minute.

## Space complexity

O(`max_parallel`) calls at the same time.

## Trade-offs

- It is slow by design and spends more calls than a guess. If the limits are documented, read them.
- It causes refusals. A service that blocks callers after too many of them should not be probed.
- To follow a limit that changes all day, adapt the client at run time instead.

## Limitations

- `quiet` must be as long as the service's window. If a stated wait is longer than that, the report is
  `unclear` and says so; without a stated wait a longer window stays unnoticed and the limit looks too
  small.
- A window that is shorter than one call looks like a limit on parallel calls.
- For a token bucket, `limit` is the size of a burst. How fast it refills is in the stated wait.
- Two limits close to each other, or a very fast refill, give `unclear` and not a guess.
- A service that lets calls wait instead of refusing them shows no limit here.
- Other clients of the same service disturb the result.
- `ProbeNotAllowed` (a `PermissionError`) for a target that is not this machine; the check reads the
  address only. For a guard that also asks the target itself, see
  [target_guard](../target_guard/README.md). `ValueError` for impossible options.
- An exception of `call` is not a refusal: it ends the probe. Cancelling ends its running calls.
- One event loop. Two probes of one service at the same time spoil each other.

## Tests

`tests/measurement/limit_probe` runs in simulated time against services with known limits: parallel,
fixed and sliding windows, borders between windows, keys, true and false waits, both limits at
once, budgets, foreign targets, errors and cancellation.
