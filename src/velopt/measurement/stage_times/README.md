# Stage times

`measurement.stage_times`

## Problem

One timer around a request says that it was slow. Was it waiting for a slot in a queue, for a
connection, for a download, or did it compute? Timers around the parts help until parts overlap:
three downloads side by side add up to three times the wait, and an outer part contains its inner
ones.

## When to use it

- A request or job passes through a queue, a pool, other services and your own code.
- Parts run side by side, as tasks or threads.
- You need to decide between "more capacity" (waiting) and "faster code" (work).

## Approach

Keep three figures per stage: the sum of all spans, the time during which at least one was open, and
the time not spent in inner stages. Split the whole period into working, waiting and untracked, so
that the parts always add up to the whole.

## Baseline implementation

[baseline.py](baseline.py) holds `OneTimer` for the whole, and `SummedParts`, which adds up the
spans of each part.

## Optimized implementation

[optimized.py](optimized.py):

1. `stage(name, waiting=...)` is a context manager for one span.
2. The clock counts how many spans of a stage are open. The time between the first opening and the
   last closing is added to `elapsed` once.
3. A context variable knows the span that encloses a new one, in the same thread or task. Tasks
   inherit it from the task that created them, so parallel inner spans are subtracted from the outer
   one once.
4. A moment is `working` if any innermost open span works, `waiting` if all of them wait, and
   `untracked` if none is open.
5. Nothing is stored for a finished span: only the figures per stage grow.

## Usage

```python
import asyncio

from velopt.measurement import StageClock


async def fetch(clock):
    with clock.stage("download", waiting=True):
        await asyncio.sleep(0.02)


async def request(clock):
    with clock.stage("load"):
        await asyncio.gather(fetch(clock), fetch(clock), fetch(clock))
    with clock.stage("compute"):
        sum(range(100_000))


clock = StageClock()
asyncio.run(request(clock))
report = clock.report()
print("working", report.working, "waiting", report.waiting, "untracked", report.untracked)
print(report.stages["download"].total, "summed,", report.stages["download"].elapsed, "elapsed")
```

## Benchmark

```bash
velopt bench measurement.stage_times --quick
```

Simulated requests wait in a queue, download several things side by side and compute. All variants
must agree about the whole time. `accounted_pct` is the share that each gives to stages, next to
`truth_pct`. The run time shows what the bookkeeping of a span costs.

## Time complexity

O(1) for each opening and closing, plus the depth of closed spans that a task has inherited.

## Space complexity

O(`max_stages` + open spans), independent of the number of spans.

## Trade-offs

- Every span takes a lock twice. For stages of a few microseconds the bookkeeping weighs as much as
  the stage; measure those with a benchmark instead.
- One clock for each request explains that request. One clock for the whole process explains the
  process: there "waiting" means that *no* request works, which is seldom.
- If nothing overlaps and nothing is nested, summed parts are enough.

## Limitations

- What waits is what you say. A stage that is marked as work but blocks on a lock counts as work.
- A new thread starts without an enclosing span, unless its context is copied (`asyncio.to_thread`
  does that).
- An inner task that outlives its outer span is subtracted only while the outer one was open.
- `total`, `exclusive` and `longest` include finished spans only; `elapsed` includes open ones.
- Safe for threads and tasks. A span is used once (`RuntimeError`); an exception inside it passes
  through and the span is still closed.
- `ValueError` for `max_stages` below 1.
- For a call to another service, the queue inside it looks like work or like one long wait. A service
  that queues calls should send its own waiting time back with the answer, so that the caller can tell
  waiting from work.

## Tests

`tests/measurement/stage_times` replays spans on a clock of its own: parallel, nested and
overlapping ones, tasks that outlive their parent, threads, errors, too many names, and random
schedules compared with a slow reference that stores every span.
