# Two lanes: light and heavy

`concurrency.two_lanes`

## Problem

A service has a few slots and one queue. Most jobs take milliseconds, some take minutes. As soon as
there are as many long jobs as slots, every short job waits for a long one to end. More slots only
move the point at which that happens, and the machine may not stand more long jobs at a time.

## When to use it

- Job sizes differ by orders of magnitude, and small ones are in the majority.
- A size can be guessed before the start, even if the guess is sometimes wrong.
- Heavy jobs need a strict limit of their own, for memory or CPU.

## Approach

Divide the slots. Light jobs have a lane that heavy ones cannot enter, and the other way round. A
job that was announced as light but goes beyond what the light lane allows stops itself, and
is started again in the heavy lane. Then a wrong guess costs a little time and harms nobody else.

## Baseline implementation

[baseline.py](baseline.py): one `asyncio.Semaphore` for all jobs.

## Optimized implementation

[optimized.py](optimized.py) has a semaphore for each lane, which serves in order of arrival:

1. `run(work)` waits for a light slot and awaits `work("light")`.
2. If `work` raises `TooHeavy`, the light slot is given back first, and only then the job waits for
   a heavy slot. So escalated jobs never clog the light lane.
3. In the heavy lane `work("heavy")` runs without the small limit. There is no third attempt.

## Usage

```python
import asyncio
from velopt.concurrency import TooHeavy, TwoLanes


async def main():
    lanes = TwoLanes(light=4, heavy=1)

    async def unpack(lane):
        rows = 50_000  # found out only while working
        if lane == "light" and rows > 1_000:
            raise TooHeavy
        await asyncio.sleep(0)
        return rows

    print(await lanes.run(unpack), "rows,", lanes.escalated, "job changed lanes")


asyncio.run(main())
```

Pass `heavy=True` when the size is known from the start. `ran_light`, `ran_heavy` and `escalated`
are counters. Run the example with `velopt demo concurrency.two_lanes`.

## Benchmark

```bash
velopt bench concurrency.two_lanes --quick
```

Heavy jobs arrive first, then many light ones, and a few that only look light. All answers are
compared. The waits of the light jobs are counted in turns of the event loop, so they do not
depend on the machine. `all_done` shows what the division costs.

## Time complexity

O(1) for each job. An escalated job does its first part twice.

## Space complexity

O(jobs that wait).

## Trade-offs

- The division wastes capacity when only one kind of job is there: its lane is full while the other
  one is empty. Heavy jobs as a group finish later than with one lane.
- With jobs of similar size it brings nothing.
- Many escalations mean that the guess or the light limit is wrong. Watch `escalated`, and see the
  cost model (`CostModel` in this package) for better guesses.

## Limitations

- A job must be repeatable up to the point where it raises `TooHeavy`: no side effects before it.
- Only the job itself can notice that it is too heavy. A job that never checks stays in the light
  lane for as long as it takes.
- A lane serves in order: within the light lane a slower job still delays the ones behind it.
- One event loop, not thread-safe. Work that blocks belongs into threads or processes; the lanes
  only decide when it may start.
- Cancelling a caller, waiting or running, gives its slot back.

## Tests

`tests/concurrency/two_lanes` checks both limits and all counters under random load, that a full
lane does not hold up the other, order within a lane, the slot that is returned before the change
of lanes, a single repetition, errors and cancellation.
