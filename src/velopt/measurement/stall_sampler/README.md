# Stall sampler

`measurement.stall_sampler`

## Problem

You know that the event loop stands still now and then, because callbacks come late. The callback
runs after the stall is over, when the function that caused it has returned. So the figure says that
something blocked, not what.

## When to use it

- Lag of an `asyncio` service is visible, and nobody knows which handler or library causes it.
- The stalls are rare, and a profiler over hours would drown them in normal work.
- You want the answer from the running service, without changing its handlers.

## Approach

Watch from a second thread, which is not held up by the loop. When the loop's sign of life is
overdue, take the stack of the loop's thread *now*. Give each stack the time that passed since the
last look, so the order of the report is by time lost.

## Baseline implementation

[baseline.py](baseline.py) repeats a callback and adds up how late it was.

## Optimized implementation

[optimized.py](optimized.py):

1. A timer in the loop writes down when the next sign of life is due.
2. A daemon thread wakes up every `interval` and compares that moment with the clock. This is all
   that happens while the loop is healthy.
3. If the sign is more than `threshold` overdue, it reads the stack of the loop's thread with
   `sys._current_frames`, keeps only names and line numbers, and adds the elapsed time.
4. The first look of a stall stands for the whole time since the sign was due, so the seconds add up
   to the length of the stall.

## Usage

```python
import asyncio
import time

from velopt.measurement import StallSampler


def read_config():
    time.sleep(0.3)  # blocks the loop


async def main():
    async with StallSampler(threshold=0.05, interval=0.01) as sampler:
        await asyncio.sleep(0.02)
        read_config()
        await asyncio.sleep(0.02)
    for site in sampler.report()[:3]:
        print(round(site.seconds, 2), "s in", site.stack[0], "called by", site.stack[1])


asyncio.run(main())
```

## Benchmark

```bash
velopt bench measurement.stall_sampler --quick
```

Both variants serve the same requests while one known function blocks. `function_named` tells
whether the report names it, `found_ms` how much time was found, next to `stall_ms`.

## Time complexity

O(1) for each sign of life and each wake-up of the thread. O(`depth`) for each look during a stall.

## Space complexity

O(`max_sites` × `depth`) names. Further stacks are added up as `other`.

## Trade-offs

- One more thread wakes up every `interval`. Larger intervals cost less and give coarser times.
- Stalls below `threshold` are not looked at. Set it to what your service can bear, not to zero.
- For the question "how often and how late", `measurement.loop_lag` is enough and has no thread.

## Limitations

- It needs `sys._current_frames`, which CPython has and other interpreters may not.
- Python can only switch threads when the blocking code lets it: a native function that keeps the
  global lock also holds up the watcher. Its stall is then seen once, at its end, or not at all. For
  those stalls see `measurement.native_hang_dump`.
- A line number is where the thread was at the look. Time between two looks goes to the later one.
- A machine without a free processor makes the loop late too; the stack then shows innocent code.
- Start and stop belong to the loop's thread. `stop` waits for the watcher, at most for one look.
- `ValueError` for values that are not positive, `RuntimeError` when started twice or without a
  loop.

## Tests

`tests/measurement/stall_sampler` checks the weights with a clock of its own, finds the name of a
known function in a real loop, checks that a healthy loop is never looked at, that the number of
stacks is limited, and that no thread or timer is left after success, failure and cancellation.
