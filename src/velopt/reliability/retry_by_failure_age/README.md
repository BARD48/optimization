# Retry by the age of the failure

`reliability.retry_by_failure_age`

## Problem

A client repeats every failed call once. That helps when a connection was cut. When the service is
overloaded, it does harm: the call has waited until its time limit, the service may still be working
on it, and now it gets the same call again. The load doubles at the worst moment, and the caller
waits twice as long for the same error.

## When to use it

- The error does not say whether it was a hiccup or overload; often both look the same.
- A call that works takes much less time than the time limit.
- The call can be repeated without harm.

## Approach

Look at the clock. What fails at once was hardly worked on: try it again. What fails after a long
wait met a service that cannot keep up: do not repeat it, and tell whoever controls the load.

## Baseline implementation

[baseline.py](baseline.py) repeats every transient error once.

## Optimized implementation

[optimized.py](optimized.py):

1. A transient error within `quick` seconds is followed by one more attempt, after `pause` seconds.
2. A transient error after more than `quick` seconds is raised at once. `on_overload(seconds)` is
   called, so that a limiter or a circuit breaker can use the information.
3. All other errors are raised at once. So is a cancellation.
4. Both attempts together have `total` seconds. The call is told how many are left; the
   asynchronous version also enforces it.
5. A note on the error says why it was not repeated.

## Usage

```python
from velopt.reliability import retry_quick_failures

attempts = []


def fetch(seconds_left):
    """Use seconds_left as the time limit of the request."""
    attempts.append(seconds_left)
    if len(attempts) == 1:
        raise ConnectionResetError("cut off")
    return "an answer"


answer = retry_quick_failures(
    fetch,
    repeatable=True,  # say so only if two effects do no harm
    quick=1.0,
    total=10.0,
    on_overload=lambda seconds: print(f"overloaded: failed after {seconds:.1f} s"),
)
print(answer, "after", len(attempts), "attempts")
```

`await retry_quick_failures_async(...)` does the same for a coroutine function.

## Benchmark

```bash
velopt bench reliability.retry_by_failure_age --quick
```

Calls to a simulated service with hiccups and one period of overload. The answers are the same.
`during_overload` counts the attempts that an overloaded service had to deal with, and `simulated_s`
is the time the caller spent.

## Time complexity

O(1): at most two attempts.

## Space complexity

O(1).

## Trade-offs

- If a slow failure was bad luck, for example a lost packet, a second attempt would have helped and
  is not made. Someone further up, a user or a later run, has to repeat it.
- `quick` has to be well below the time limit and above the time a refusal takes. If a normal call
  is nearly as slow as the time limit, the age says nothing.
- For several attempts with growing pauses, or for errors that ask for a certain wait, use
  `reliability.retry_policy`. The two do not belong around the same call.

## Limitations

- An overloaded service can also refuse quickly. If it says so, with a status for example, turn
  that into an error that is not in `transient`.
- The synchronous version cannot stop a call. Use the seconds it is given as the time limit.
- `asyncio.timeout` runs on the time of the event loop; `clock` only measures the age.
- An error raised by `on_overload` replaces the original one, which stays its `__context__`.
- `ValueError` unless `0 < quick < total` and `pause` is not negative, and for a `transient` that
  would catch cancellations.
- No state, so it may be used by many threads and tasks.

## Tests

`tests/reliability/retry_by_failure_age` runs both versions with a hand-made clock or simulated
time: quick and slow failures, the border between them, the total time, calls that must not be
repeated, other errors, and cancellation during a call and during the pause.
