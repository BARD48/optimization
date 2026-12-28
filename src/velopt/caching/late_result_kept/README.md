# Late results are kept

`caching.late_result_kept`

## Problem

A caller waits for at most two seconds, and the report takes three. The usual time limit cancels
the work at that moment, so nearly finished work is thrown away. The next caller starts from
nothing, waits for two seconds and gets nothing either. The machine is busy and nobody is served.

## When to use it

- Work is costly, takes sometimes longer than a caller waits, and is asked for again: reports,
  previews, summaries, searches over much data.
- The caller has something else to show meanwhile: an older result, a shorter one, "not ready yet".

## Approach

There are two limits. The caller's patience decides how long this caller waits. The work's own limit
decides how long the work may run. Between the two the work goes on in the background, and its
result is there for the next caller.

## Baseline implementation

[baseline.py](baseline.py) runs the work under the caller's time limit. Results that come in time
are cached.

## Optimized implementation

[optimized.py](optimized.py), `LateResults`, for `asyncio`:

1. `get` returns a kept result at once. Otherwise it joins the running work for the same scope and
   key, or starts it in a task that belongs to the object.
2. After `patience` seconds the caller gets its `fallback`. The task is not touched.
3. `work_limit` ends work that takes too long.
4. Every value goes through `valid` before it is stored, late or not. A value that is not accepted,
   an exception and the limit are failures. They are remembered for `failure_for` seconds, so that
   a broken source is not asked by each caller in turn.
5. At most `max_running` works run. Above that a caller gets the fallback at once and nothing is
   started.
6. `aclose(drain)` waits for running work if you want it to, then cancels it and waits for its end.

## Usage

```python
import asyncio
from velopt.caching import LateResults


async def report():
    await asyncio.sleep(0.05)  # a slow query
    return "42 pages"


async def main():
    async with LateResults(work_limit=60, keep_for=600) as results:
        for patience in (0.01, 1, 0):
            answer = await results.get(
                "report 2030", report, scope="team a", patience=patience, fallback="not ready"
            )
            print(answer)


asyncio.run(main())
```

Run the example with `velopt demo caching.late_result_kept`.

## Benchmark

```bash
velopt bench caching.late_result_kept --quick
```

Callers with little patience ask for reports, most of which take longer. Waiting is simulated. Each
answer must be the right report or the fallback, and whoever got a report from the baseline must get
the same one. What counts is the share of callers who got a report and how much work was started.

## Time complexity

O(1) bookkeeping for each call. The work runs once for each key and `keep_for` period, not once for
each caller who gave up.

## Space complexity

At most `max_entries` results and `max_running` tasks. An expired result is removed when its key is
asked for or when the place is needed.

## Trade-offs

- Work for which nobody comes back is finished all the same. If questions seldom repeat, this uses
  more resources than cancelling.
- The fallback has to be honest: tell the user that the result is still being made.
- If nobody needs the result once the caller has left, cancel the work instead.

## Limitations

- **The work must own what it uses.** A database session or a file that belongs to the request is
  closed when the caller leaves; open such things inside the work.
- Scope and key must name everything the result depends on, above all the permissions of the
  caller. Work of two callers with the same scope and key is shared, and it sees the context
  variables of the first one.
- `get` raises `WorkFailed` for a failure, `ValueError` for a missing scope or a negative patience,
  and `RuntimeError` after `aclose()`. Only those who waited see the original exception as
  `__cause__`; later callers see its text.
- The limits work by cancellation. Work that blocks the event loop or swallows the cancellation is
  not stopped by them.
- Results live in this process and are lost when it ends. All callers get the same object: do not
  change it in place.
- One event loop, not thread-safe.

## Tests

`tests/caching/late_result_kept` runs on an event loop whose clock jumps to the next timer. It
covers joining, cancelled callers, the hard limit, late values that are not valid, remembered
failures, scopes, all bounds, and closing with and without a time to drain.
