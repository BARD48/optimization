# Continuations first

`concurrency.continuations_first`

## Problem

A job takes several steps, and each step needs one of a few slots. With one bounded queue in front
of the slots, every step can be refused. When the service is busy, that hits jobs whose first steps
are already done: the work is thrown away, often repeated, and the service gets busier still.

## When to use it

- A job is more than one step, and a job that stops in the middle is worth nothing.
- New work may be refused ("try again later"), and it is better to say so at once.
- The steps are asyncio code on one event loop.

## Approach

Put the bound on jobs instead of steps, and check it once, at the door. Whoever is in always gets a
place in line. Later steps go first, because they finish something, but new jobs keep a share of
the slots so that they are not passed over for ever.

## Baseline implementation

[baseline.py](baseline.py) is a semaphore with a limit on waiting steps, whatever job they are of.

## Optimized implementation

[optimized.py](optimized.py):

1. `admit()` counts the job or raises `GateFull` at once.
2. `step()` waits in one of two lines: first steps in one, later steps in the other.
3. A free slot goes to the line of later steps. If new jobs wait as well, at least every
   `new_every`-th slot goes to them.
4. A job has one step at a time, so at most `max_jobs` steps can wait.

## Usage

```python
import asyncio

from velopt.concurrency import AdmissionGate, GateFull

gate = AdmissionGate(slots=2, max_jobs=10)


async def job(number):
    with gate.admit() as admission:
        async with admission.step():
            await asyncio.sleep(0.01)  # fetch
        async with admission.step():
            await asyncio.sleep(0.01)  # work with it; never refused
    return number


async def main():
    results = await asyncio.gather(*(job(n) for n in range(12)), return_exceptions=True)
    print(sum(isinstance(result, GateFull) for result in results), "refused, none midway")


asyncio.run(main())
```

| Name | Meaning |
|---|---|
| `slots` | steps that run at the same time |
| `max_jobs` | jobs that are in: waiting, running or between two steps |
| `new_every` | while new jobs wait, one of so many slots is theirs; 1 gives them every slot |
| `gate.jobs`, `gate.waiting` | jobs that are in; waiting first and later steps |

## Benchmark

```bash
velopt bench concurrency.continuations_first --quick
```

More jobs of four steps arrive than the slots can do, in simulated time. Every job has exactly one
end, and jobs finished by both ways have the same answer. `steps_thrown_away` counts steps that
were done for jobs refused later.

## Time complexity

O(1) for each step.

## Space complexity

O(`max_jobs`).

## Trade-offs

- For jobs of a single step it is a bounded queue and brings nothing.
- New jobs wait longer for their first slot, or are refused earlier. That is the point: they have
  cost nothing yet.
- A job that is in but idle, for example while it waits for a person, counts all the time. Leave
  the gate for such a pause, or choose `max_jobs` accordingly.
- `max_jobs` also bounds memory. A larger number only makes the lines longer.

## Limitations

- `GateFull` when no more jobs may come in. Within a job, `step()` is never refused; it waits.
- `RuntimeError` for a second step at the same time in one job, or a step after leaving.
- `ValueError` if `slots` or `new_every` is below 1 or `max_jobs` below `slots`.
- A cancelled wait gives its place back, also when the slot arrives at the same moment.
- It has no time limit. Put `asyncio.timeout` around a step or a job.
- One event loop. Not thread-safe.

## Tests

`tests/concurrency/continuations_first` covers random loads, the bounds on running and waiting
steps, the order of the two lines, the share of new jobs, cancellation at every point, and errors
inside of a step.
