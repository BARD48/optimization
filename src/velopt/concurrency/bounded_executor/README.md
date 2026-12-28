# Bounded thread pool

`concurrency.bounded_executor`

## Problem

`ThreadPoolExecutor` limits how many jobs run. It does not limit how many wait: every `submit`
succeeds at once, and the queue holds the job, its arguments and all they refer to. A producer
that is faster than the workers therefore fills memory, and a job may start long after anyone still
needs it. `Executor.map` reads its whole input before it returns.

## When to use it

- Jobs carry data (blocks, pages, rows) and their producer can outrun the workers.
- A service should say "busy" early and not collect a long backlog.
- The input is a long or endless iterator, and results are wanted in its order.

## Approach

Count places, not only threads: `max_workers` jobs run, `max_waiting` more may wait. A producer that
finds no place waits for one, or gets an error it can act on. Back pressure then reaches the source
without any extra code.

## Baseline implementation

[baseline.py](baseline.py) is `ThreadPoolExecutor` itself, with a counter for how many jobs waited.

## Optimized implementation

[optimized.py](optimized.py) keeps its own queue, in order of arrival, and uses a
`ThreadPoolExecutor` only to run at most `max_workers` runners that empty it:

1. `submit` waits on a condition until fewer than `max_workers + max_waiting` jobs are unfinished,
   or raises `Busy` after `timeout`.
2. A place is given back on success, on error and on cancellation. A job that is cancelled while it
   waits leaves the queue at that moment; in the plain pool it stays until a worker finds it.
3. The place is free before the future is done, so whoever has seen a result can submit again.
4. `map` holds a window of futures: one more input is read when one more result is taken.

## Usage

```python
from velopt.concurrency import BoundedExecutor, Busy

with BoundedExecutor(max_workers=4, max_waiting=8) as pool:
    for length in pool.map(len, (b"x" * size for size in range(100))):
        assert length < 100

with BoundedExecutor(max_workers=1, timeout=0) as pool:  # never blocks
    try:
        print(pool.submit(sum, [1, 2, 3]).result())
    except Busy:
        print("try again later")
```

| Argument | Meaning |
|---|---|
| `max_workers` | jobs that run at the same time |
| `max_waiting` | further jobs that may wait; default 0 |
| `timeout` | seconds `submit` may block; `None` is for ever, `0` is not at all |

It is an `Executor`: `submit`, `map`, `shutdown` and `with` work as usual. `peak_waiting` says how
long the queue ever was. Run the example with `velopt demo concurrency.bounded_executor`.

## Benchmark

```bash
velopt bench concurrency.bounded_executor --quick
```

A producer makes blocks one at a time and the pool hashes them. All digests are compared. The
interesting columns are the peak of waiting jobs and Python's peak memory.

## Time complexity

O(1) for each job, as in the plain pool. Each job takes the lock a few more times.

## Space complexity

O(`max_workers` + `max_waiting`) jobs with their data. The plain pool holds O(jobs submitted).

## Trade-offs

- It is not faster. When memory is no concern and the number of jobs is known and small, the plain
  pool does the same with less locking.
- For very short jobs the extra locking and the hand-over between producer and workers are felt.
  Put several of them into one job.
- A small `max_waiting` keeps memory low but can leave workers idle when the producer is uneven.

## Limitations

- `submit` blocks the calling thread. On an event loop use `timeout=0`, or a pipeline made for it.
- A job that submits to its own pool and waits for the answer can block for ever, as in every
  limited pool.
- `Busy` (a `RuntimeError`) means no place in time; `RuntimeError` after `shutdown`. Callers that
  are blocked in `submit` when the pool is shut down get that error too.
- Several blocked producers are served in no promised order.
- `map` starts nothing until the first result is requested. If a job fails, those that wait are
  cancelled and those that run are left to finish.
- All methods are safe to call from any thread. A running job cannot be stopped.

## Tests

`tests/concurrency/bounded_executor` compares results with the plain pool, counts running and
waiting jobs under six producers, and covers refusal, timeouts, errors, cancellation (also while
it races with the start), lazy reading by `map`, shutdown, and that no thread or data is left.
