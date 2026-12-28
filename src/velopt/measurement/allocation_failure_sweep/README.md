# Sweep of failing steps

`measurement.allocation_failure_sweep`

## Problem

A function has a guard: if memory runs out in the fast path, it takes the slow one. A test proves it
for the computation. In use, memory runs out two lines later, while the result is being put
together. The error escapes the guard, or half a result is returned, or a handle stays open.

## When to use it

- A function promises a fallback or a clean error when something runs out: memory, disk space,
  connections, a remote service.
- It has several steps that can fail, and cleaning up depends on how far it got.
- You can pass it a hook for these steps.

## Approach

Let the first step fail, then the second, and so on, until the function runs through without meeting a
failure. After each run look at what came out, and whether everything was given back.

## Baseline implementation

[baseline.py](baseline.py) has the two tests that people write: the happy path, and a failure at the
first opportunity.

## Optimized implementation

[optimized.py](optimized.py):

1. The function takes a hook and makes its steps through it: `step(bytearray, size)` in place of
   `bytearray(size)`, or `step()` before a statement. In normal use you pass a plain
   `lambda make, *args: make(*args)`.
2. A first run without a fault gives the expected result.
3. Run number n raises `error` in the n-th step, once. The steps after it work, so a fallback may use
   the hook too.
4. A run is good if its result is accepted or its error is listed in `clean`. Anything else is
   reported with the number of the step.
5. `gauge` is read after each run and compared with its level before. If it has risen, reference cycles
   are collected first.
6. The sweep ends with the first run in which no step was left to fail, or at `max_steps`.

## Usage

```python
from velopt.measurement import sweep_failures


class CannotBuild(Exception):
    """What this function documents."""


def build(count, step):
    try:
        numbers = step(list, range(count))
    except MemoryError:
        raise CannotBuild from None
    return step(tuple, numbers)  # outside the guard


report = sweep_failures(lambda step: build(3, step), clean=(CannotBuild,))
print(report.value, [outcome.ended for outcome in report.outcomes])
print(report.problems)  # ('step 2: error escaped (MemoryError)',)
```

In a test: `assert not report.problems`. Pass `gauge=lambda: pool.in_use`, or the number of open files,
to look for leaks, and `release=lambda result: result.close()` if the result itself holds something.
For a coroutine use `lambda step: asyncio.run(work(step))`.

## Benchmark

```bash
velopt bench measurement.allocation_failure_sweep --quick
```

One sound function and three with a planted weakness go through two tests and through a sweep.
`weak_found` counts those that were found out.

## Time complexity

O(n²) steps for a function with n steps: it runs n + 2 times.

## Space complexity

One short line for each step.

## Trade-offs

- The function needs a parameter for the hook. That is a small price where steps are few and large,
  and too much in an inner loop: there, put one `step()` in front of the loop.
- For functions with thousands of steps, sweep a small input.
- It is a tool for tests, not for production.

## Limitations

- Only steps that go through the hook can fail. Python itself allocates in many other places; the
  interpreter is not patched, so these are not reached.
- One failure for each run. Two failures at once, or memory that stays short, are not tried.
- The function must do the same steps each time. With threads the numbering depends on their order.
- An error in a run without a fault is raised as it is. `ValueError` if the hook is never used, if the
  function leaks without a fault, or if its own result is not accepted; `SweepIncomplete` beyond
  `max_steps`.
- A function that hangs after a failure hangs the sweep. Give the test a time limit.

## Tests

`tests/measurement/allocation_failure_sweep` sweeps functions with known weaknesses in every
position, clean errors, leaks in cycles, results that hold a handle, retries, real files, and checks
that the sweep ends.
