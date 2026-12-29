# Memory admission

`reliability.memory_admission`

## Problem

A service limits how many large jobs run at once, and still runs out of memory. A limit on the
number says nothing about size: four small files are harmless, four large ones together are not. If
the number is set low enough for the worst case, small jobs wait for no reason.

## When to use it

- Jobs differ a lot in the memory they need, and the need can be estimated before the start, for
  example from the size of a file or the number of rows.
- Several kinds of jobs, in threads or in an event loop, share one process.

## Approach

Give the process a budget in bytes. Each job declares an estimate and starts when that much is
free. Jobs wait in the order of arrival, or are refused at once. When a job learns its real size, it
corrects its share.

## Baseline implementation

[baseline.py](baseline.py) is a semaphore that lets in a fixed number of jobs.

## Optimized implementation

[optimized.py](optimized.py) keeps one number, the bytes reserved, and one queue, under one lock:

1. A job gets its share at once if the queue is empty and the share is free. Otherwise it joins the
   end of the queue, or gets `BudgetFull` when it does not want to wait or the queue is full.
2. Whenever bytes come back, jobs leave the front of the queue as long as the first one fits. No
   job overtakes, so a large job cannot starve.
3. A job larger than the whole budget is charged the whole budget. It therefore starts when nothing
   else is reserved, and nothing else starts beside it.
4. The share is tied to a `with` block. An error, a cancellation or a timeout gives it back, also
   when the cancellation arrives in the moment the share is granted.

## Usage

```python
from velopt.reliability import MemoryBudget

budget = MemoryBudget(512 * 1024 * 1024, max_waiting=100)


def convert(data: bytes) -> int:
    with budget.reserve(len(data) * 4, timeout=30) as held:  # the estimate
        pixels = data * 2
        held.resize(len(pixels))  # the real size
        return len(pixels)


print(convert(b"abc"), budget.used, budget.peak)
```

In an event loop, use `async with budget.reserve(...)` on the same budget. Run the example with
`velopt demo reliability.memory_admission`.

## Benchmark

```bash
velopt bench reliability.memory_admission --quick
```

Both variants run the same jobs, which really allocate their memory. The results must be equal. The
figure to look at is `peak_share_of_limit`: the bytes reserved at the worst moment, divided by the
bytes allowed. The limit on jobs is set to the number that fits when all jobs have average size.

## Time complexity

O(1) for a job that is let in or leaves, plus O(1) for each job it lets in. Giving up while waiting
is O(n) in the length of the queue.

## Space complexity

O(n) for n waiting jobs.

## Trade-offs

- It costs a little more than a semaphore. For jobs that really are large this does not matter; for
  tiny jobs use a semaphore, or no limit at all.
- Strict order means that small jobs wait behind a large one, although they would fit. That is the
  price for never starving the large one.
- If all jobs have about the same size, a limit on their number does the same with less.

## Limitations

- The budget counts what jobs declare. It neither measures nor limits real memory: an estimate that
  is too low is not noticed. To enforce a limit, run the job in a child process.
- `resize` to a larger amount never waits, because two jobs that wait while holding a share can
  block each other. It raises `BudgetFull` and leaves the share as it was.
- `BudgetFull` is raised when there is no room in time or too many jobs wait; `ValueError` for
  negative amounts; `RuntimeError` when a reservation is entered twice.
- Threads and event loops can use one budget at the same time. `with` blocks its thread, so inside
  a coroutine use `async with`. Several processes each need a budget of their own.
- If the size is learned only while the input is read,
  [growing_reservations](../growing_reservations/README.md) lets jobs wait for more without a
  deadlock, at the price of a bound above the budget.

## Tests

`tests/reliability/memory_admission` checks with random jobs in threads and in an event loop that
the budget is never exceeded and is empty at the end. It covers the order of the queue, oversized
jobs, corrections in both directions, refusal, timeouts, errors, and cancellation before, after and
at the moment of admission.
