# Shared deadline

`concurrency.shared_deadline`

## Problem

A request goes through several steps: look something up, ask a service, write the result. Each step
has its own timeout, chosen with care. But nobody adds them up. If every step is a little slow, the
request goes on long after the caller has given up, and takes capacity from others for an answer
that nobody receives.

## When to use it

- A caller waits for a limited time, and its request has more than one step.
- Steps call each other, or other services, and each has its own idea of a good timeout.
- The last step (saving, answering) needs some time that earlier ones must not use up.

## Approach

Fix the moment by which everything has to be done, once, when the request comes in. Hand that
moment to every step. A step takes the smaller of its own timeout and what is left, less a reserve
for the steps after it. A step that has no time left is not begun.

## Baseline implementation

[baseline.py](baseline.py): every step gets the same full timeout.

## Optimized implementation

[optimized.py](optimized.py) is a small immutable object around one reading of a monotonic clock:

- `remaining` is what is left, `child(own, reserve=...)` the deadline of a step. A child never ends
  after its parent.
- `timeout(own, reserve=...)` is the same as a number, for libraries that take seconds. It raises
  `DeadlineExceeded` when nothing is left.
- `await run(work)` cancels `work` at the deadline, and does not call it if that has passed.
- Clocks of two processes cannot be compared. So the deadline travels as a duration: send
  `remaining`, and call `Deadline.after` on the other side. Pickling does this by itself.

## Usage

```python
import asyncio
from velopt.concurrency import Deadline, DeadlineExceeded


async def handle(deadline):
    found = await deadline.child(0.5, reserve=0.2).run(lambda: asyncio.sleep(0, "found"))
    headers = {"X-Time-Left": f"{deadline.remaining:.3f}"}  # for the next service
    return found, headers


async def main():
    print(await handle(Deadline.after(2.0)))
    try:
        await Deadline.after(0.01).run(lambda: asyncio.sleep(10))
    except DeadlineExceeded as error:
        print(error)


asyncio.run(main())
```

Run the example with `velopt demo concurrency.shared_deadline`.

## Benchmark

```bash
velopt bench concurrency.shared_deadline --quick
```

Requests of five steps run on a simulated clock, for callers who wait one second. Every caller must
get the same answer, or none, in both variants. `wasted_s` is the simulated time spent after the
caller had left, `late_steps` the steps that were begun after that.

## Time complexity

O(1): a clock reading and a subtraction for each step.

## Space complexity

O(1).

## Trade-offs

- With a single step, a plain timeout does the same.
- A step that is given little time may fail although it would have succeeded with a moment more.
  That is intended: its result would have come too late.
- Work that should be finished in any case, such as a payment that has begun, must not be tied to
  the caller's deadline.

## Limitations

- The steps have to cooperate: a library without a timeout does not stop. `run` cancels at the next
  `await`; code that blocks the event loop is not interrupted.
- Work that catches the cancellation and takes long to clean up ends later than the deadline.
- The time on the way to another process is not counted. Keep a `reserve` for it.
- `DeadlineExceeded` is a `TimeoutError`. A `TimeoutError` of the work itself is passed on
  unchanged.
- Negative durations and NaN are a `ValueError`; `math.inf` means no limit.
- Safe to share between threads and tasks, because it never changes.

## Tests

`tests/concurrency/shared_deadline` uses clocks of its own. It checks the arithmetic, that children
never outlast their parents, that all steps together stay within the deadline, refusal without
starting, cancellation and cleanup at the deadline, errors of the work itself, and the way through
pickle.
