# Dependency graph

`concurrency.dependency_graph`

## Problem

A job has steps, and some need the results of others. Written down as a list, they run one after
another, although many have nothing to do with each other and only wait: for a database, a file, a
service.

## When to use it

- The steps and what they need are known before the start.
- Most of the time is spent waiting, or in threads or processes that the steps start.
- Failures must stop the whole job without leaving anything running.

## Approach

Write down for each step what it needs, not when it runs. Start a step when the last of its inputs
has arrived.

## Baseline implementation

[baseline.py](baseline.py) sorts the steps topologically and awaits them one by one.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks the graph first. A cycle or an unknown input raises `GraphError` before anything runs.
2. Keeps the ready steps in a queue and starts them as tasks, at most `limit` at a time.
3. Each step reports its end to a queue. `graphlib.TopologicalSorter` from the standard library
   then says which steps have become ready.
4. A step that returns `SKIPPED` leaves out everything that needs it.
5. The first error cancels the running steps, waits for their cleanup and is then raised.

## Usage

```python
import asyncio

from velopt.concurrency import Step, run_graph


async def load_orders():
    return [3, 4]


async def load_rate():
    return 2


async def total(orders, rate):
    return sum(orders) * rate


async def main():
    steps = {
        "orders": Step(load_orders),
        "rate": Step(load_rate),
        "total": Step(total, needs=("orders", "rate")),
    }
    outputs = await run_graph(steps, limit=8)
    print(outputs["total"])


asyncio.run(main())
```

A step is called with the outputs of its `needs`, in that order. The result has the output of
every step under its name; steps that were left out have `SKIPPED`.

## Benchmark

```bash
velopt bench concurrency.dependency_graph --quick
```

Random graphs whose steps wait in simulated time. The outputs are the same. `simulated_s` is the
time from the first start to the last end.

## Time complexity

O(steps + edges) for the bookkeeping. The wait is the longest path through the graph if `limit`
allows it, instead of the sum of all steps.

## Space complexity

O(steps + edges). Every output is kept until the end.

## Trade-offs

- A graph that is a chain gains nothing.
- Steps that compute in Python itself share one thread and gain nothing; let them call a thread or
  process pool.
- More steps wait at the same time, so they use more connections and memory. Set `limit`.
- For three or four fixed steps, `concurrency.early_start` reads more easily.

## Limitations

- The graph is fixed. A step cannot add steps.
- Only the first error is raised. An error of another step that failed at the same time is
  dropped.
- A step that ignores its cancellation delays the error until it has ended.
- There is no retry and no saving of results: a repeated run starts from the beginning.
- `limit` below 1 raises `ValueError`.
- One run belongs to one event loop. Several runs at the same time are independent.

## Tests

`tests/concurrency/dependency_graph` compares random graphs with the run in series, checks that no
step starts before its inputs, and covers the limit, cycles, unknown names, skipping, failures,
cancellation and cleanup.
