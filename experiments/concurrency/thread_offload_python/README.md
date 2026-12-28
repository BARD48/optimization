# Python computation in threads

`concurrency.thread_offload_python`

**An experiment, not a recommendation.** With the usual build of Python it brings nothing.

## Problem

A loop computes something in Python, the machine has many cores, and only one of them is busy. A
thread pool is the shortest way to use the others, or so it seems.

## When to use it

- On a free-threaded build of Python (3.13t, 3.14t), where threads really run side by side.
- If the function spends most of its time in code that releases the interpreter lock, such as
  compression, hashing of large buffers, or many array operations. Then it is not a computation in
  Python any more.

## Approach

Divide the items into runs and give them to a pool of threads.

## Baseline implementation

[baseline.py](baseline.py) is a loop.

## Optimized implementation

[optimized.py](optimized.py):

1. Makes about four runs for each thread, so that handing over is rare and an uneven load still
   spreads.
2. Collects the results in the order of the items.
3. After an error drops the runs that have not begun, waits for the others and raises it.

## Usage

```python
from experiments.concurrency.thread_offload_python import map_in_threads


def digits(number):
    return sum(int(digit) for digit in str(number**50))


print(sum(map_in_threads(digits, range(1000), workers=4)))
```

## Benchmark

```bash
velopt bench concurrency.thread_offload_python --quick
```

A computation that never leaves the interpreter, in a loop and in two and four threads, with equal
results. `cores_used` is the processor time divided by the elapsed time: with a global lock (`gil`
in the report's environment) it does not rise above one, however many threads there are. The clock
for processor time is coarse on some systems, so look at the larger data sets.

On a machine that is busy with other programs, do not judge by the elapsed time. The operating
system may give several threads their turns sooner than one, although the work is the same.

## Time complexity

That of the loop. Without an interpreter lock it is divided by the number of threads, as far as
there are cores and the threads do not share data.

## Space complexity

O(items) for the runs and the results, plus a stack for each thread.

## Trade-offs

**Why it is not recommended:** the global interpreter lock lets one thread at a time run Python
code. The threads take turns on one core, and the switching comes on top. Other threads, an event
loop among them, get their turn later as well.

**What changes on a free-threaded build:** there is no such lock, so the threads compute at the
same time and the total time can fall with the number of cores. Single-threaded code is somewhat
slower there, objects that are shared and changed by all threads slow each other down, and an
extension module that does not support it switches the lock on again. Run the benchmark with that
build to see what it does for you.

What helps with the usual build: a better algorithm, a library that computes outside of Python, or
`concurrent.futures.ProcessPoolExecutor` for work that is large compared to its input and output.

## Limitations

- `function` must be safe to call from several threads.
- The items are put into a list first, so it is not for endless sources.
- After an error or Ctrl-C, the runs that have begun go on to their end; a thread cannot be
  stopped from outside.
- `ValueError` for `workers` below 1.

## Tests

`tests/experiments/concurrency/thread_offload_python` compares results and order with the loop for
many lengths and numbers of workers, and covers errors, dropped runs and that no thread is left.
