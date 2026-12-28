# Smallest first, with patience

`concurrency.smallest_first`

## Problem

In a first-in, first-out queue one big job delays all the small ones behind it. Sorting by size
gives the lowest average wait that is possible, but creates a new problem: as long as small jobs
keep coming, a big one is never started.

## When to use it

- One queue, few workers, and jobs of very different size.
- The size is known or can be estimated when the job arrives.
- There is a wait that nobody should exceed for the sake of others.

## Approach

Serve by size, but give each job a patience. A job that has waited longer than that goes before
everything else. Small patience makes the queue behave like first in, first out; endless patience
makes it strictly smallest first. The value in between says how much delay a big job may suffer so
that small ones are quick.

## Baseline implementation

[baseline.py](baseline.py) has both extremes: `FifoQueue` and `SmallestFirstQueue`.

## Optimized implementation

[optimized.py](optimized.py) keeps two heaps over the same items:

1. One by `(size, arrival)`, the other by `(moment the patience ends, arrival)`.
2. `pop` looks at the second one. If its first item is late, that is the next item; otherwise it is
   the first of the other heap.
3. An item taken from one heap is still listed in the other. Such entries are skipped when they
   surface, and a heap that consists mostly of them is rebuilt, so it does not grow in a queue that
   is never empty.

## Usage

```python
from velopt.concurrency import AgingQueue

queue = AgingQueue(patience=30.0)  # seconds
queue.push("yearly report", size=500_000)
queue.push("one invoice", size=3)
queue.push("another invoice", size=3)
queue.push("customer on the phone", size=9_000, patience=0)

while len(queue):
    print(queue.pop())
```

`size` can be any number that grows with the work. `clock` replaces `time.monotonic` in tests and
simulations. Run the example with `velopt demo concurrency.smallest_first`.

## Benchmark

```bash
velopt bench concurrency.smallest_first --quick
```

A simulated worker that can just keep up serves many small jobs and a few big ones. All variants
must do the same jobs. The waits are simulated seconds and the same on every machine; the measured
time is what the queue costs.

## Time complexity

O(log n) on average for `push` and `pop`. A single `pop` that rebuilds a heap is O(n). The plain
queue is O(1).

## Space complexity

O(n) for n waiting items, with up to two entries for each in both heaps.

## Trade-offs

- It costs more for each item than a `deque`. That matters only if the jobs are tiny.
- **It cannot help a worker that is overloaded for long.** Then every job runs out of patience, and
  the queue turns into first in, first out. Limit what comes in.
- Patience much shorter than the usual wait has the same effect, for the same reason.
- If one sender causes the load, let the senders take turns instead (`FairQueue` in this package).

## Limitations

- The order is right only if the sizes are. A wrong size costs waiting time, nothing else.
- "Late" means that a job goes first when a worker is free, not that it starts at that moment. If
  several are late, they are served by the end of their patience.
- A running job is not interrupted.
- Not thread-safe: use it from one event loop, or hold a lock. `pop` on an empty queue raises
  `IndexError` and does not wait.
- Negative sizes, negative patience and NaN are a `ValueError`. Infinity is allowed for both.

## Tests

`tests/concurrency/smallest_first` uses a clock of its own. It compares the order with a simple
model under random load and with both extremes, and checks the longest wait under endless small
jobs, equal sizes, patience for single items, that old entries do not pile up, and refused numbers.
