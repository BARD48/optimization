# Reservations that grow without deadlock

`reliability.growing_reservations`

## Problem

How much memory a job needs is learned only while it reads its input. If each job reserves the
worst case before it starts, most of the budget stays idle. If jobs ask for more as they go and
wait while they hold their share, all of them can wait for each other, for ever.

## When to use it

- The size of a job shows only on the way: pages of a file, rows of a result, items of a stream.
- Most jobs stay far below the largest one that must be possible.
- A job can stop where it asks for more, without holding a lock that others need.

## Approach

Jobs reserve in steps and wait when the budget is used up. One job is never made to wait: the
oldest holder. It may go over the budget, up to the limit of one job. So there is always a job that
can go on, finish and give its share back.

**Why it cannot deadlock.** Look at any moment at which a job waits. If somebody holds bytes, the
oldest holder is not waiting: it is granted whatever it asks, and it is woken when the place falls
to it while it waits. It therefore runs, and ends. If nobody holds bytes, the first in the queue is
served at once. So some job always moves.

**Why the bound holds.** Whoever is not the oldest holder gets bytes only if the total stays within
the budget, so the others together never hold more than the budget. The oldest holds at most
`job_limit`. The sum is at most `budget + job_limit`.

## Baseline implementation

[baseline.py](baseline.py) reserves the worst case of a job before it starts.

## Optimized implementation

[optimized.py](optimized.py), `GrowingBudget`:

1. `job()` in a `with` or `async with` block; `grow(n)` or `await agrow(n)` for each step.
2. The oldest holder is served at once, past the queue and the budget.
3. Others are served in the order in which they asked, and only within the budget.
4. When the oldest ends, the next oldest takes its place and is woken if it waits.
5. A request that ends in a timeout or a cancellation changes nothing, also if it was granted in
   that very moment. Leaving the block gives everything back.

## Usage

```python
from velopt.reliability import GrowingBudget

budget = GrowingBudget(512 * 1024 * 1024, job_limit=128 * 1024 * 1024)

with budget.job() as job:
    for page in (b"first page", b"second page"):
        job.grow(len(page) * 4, timeout=30)  # known only now
print(budget.used, budget.peak)
```

In an event loop, use `async with budget.job()` and `await job.agrow(n)` on the same budget. Set
`budget` to the memory you can spare **minus** `job_limit`. Run the example with
`velopt demo reliability.growing_reservations`.

## Benchmark

```bash
velopt bench reliability.growing_reservations --quick
```

Jobs that allocate their memory piece by piece, within the same total memory for both variants. The
results must be equal. Looked at are the jobs that ran at once, the rounds of the event loop until
all were done, and the peak. It pays in the small set, where all jobs fit. In the others many jobs
start together, fill the budget with half-read inputs and then move one after another: they need
more rounds than with worst-case reservations.

## Time complexity

O(1) for a step that is served at once. Serving w waiting requests, or removing one from the queue,
is O(w) each.

## Space complexity

One entry for each job that holds bytes and one for each that waits.

## Trade-offs

- **A burst of jobs can make it slower than worst-case reservations.** When the budget is full of
  partly read inputs, only the oldest job is sure to move. Put a limit on the number of jobs that
  start, so that most of them can finish within the budget.
- The bound is above the budget. To stay within a fixed memory, the budget must be that much
  smaller, so with jobs that all reach the limit, fewer run than with worst-case reservations.
- A job can stop in the middle, with part of its input in memory. When the budget is tight, jobs
  move one after another, and the oldest one decides how fast. A slow or stuck oldest job holds
  everybody back; limit the time a job may take.
- If the size is known before the start, `reliability.memory_admission` is simpler and never stops
  a job half way. Its `resize` refuses a larger share instead of waiting for it.

## Limitations

- The budget counts what jobs ask for. It does not measure or limit real memory.
- A job that holds bytes must not wait for another job of the same budget: not for a second
  `job()` in the same thread or task, nor for a result that needs one. The proof assumes that a job
  which is not waiting here will end.
- `JobTooLarge` above `job_limit`, `BudgetTimeout` after `timeout`, `ValueError` for negative
  numbers, `RuntimeError` outside the block or for a second request of a waiting job.
- `grow` blocks its thread; inside a coroutine use `agrow`, or the loop may stand still with all
  jobs on it. A job belongs to one thread or task.
- A large request at the head of the queue keeps smaller ones behind it, although they would fit.
- Bytes are not given back one by one; a job gives all back when it ends.
- Several processes each need a budget of their own.

## Tests

`tests/reliability/growing_reservations` shows the deadlock of plain waiting on a schedule that
this budget finishes, runs random schedules in an event loop with a check after every step that
somebody can move and that the bound holds, random jobs in threads, and covers the order of the
queue, the passing of the oldest place, timeouts, errors, release, and cancellation at the moment
of the grant.
