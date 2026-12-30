# Threads inside one native call

`native.inner_threads`

**An experiment:** correct, but not recommended as a default. See Trade-offs.

## Problem

One large request is computed in a single thread while other cores are idle. It is tempting to let
the compiled function start threads by itself, so that every caller gets faster without a change.

## When to use it

- One program, one request at a time, and cores that nobody else uses: a script, a notebook, a batch
  job.
- The call takes many milliseconds, so that starting threads does not matter.

## Approach

The call starts a limited number of threads that end with it. They take parts of the rows from a
common pile until none is left. Each answer is computed by one thread in the usual order, so the
result does not depend on the number of threads.

## Baseline implementation

[baseline.py](baseline.py) leaves the threads to the caller: it cuts the rows into one part for each
thread of a pool, and each part is one native call that releases the interpreter lock.

## Optimized implementation

[optimized.py](optimized.py): `dot_many_threads(matrix, query, threads=n)` makes one call. The
default is one thread; more must be asked for. Without the extension it computes in Python in one
thread.

## Usage

```python
from array import array

from experiments.native.inner_threads import dot_many_threads

matrix = memoryview(array("d", [1, 2, 3, 4, 5, 6]).tobytes()).cast("d")
query = memoryview(array("d", [10, 1]).tobytes()).cast("d")
assert dot_many_threads(matrix, query, threads=2) == [12.0, 34.0, 56.0]
```

Run the example with `velopt demo native.inner_threads`.

## Benchmark

```bash
velopt bench native.inner_threads --quick
```

Compares one thread for each request, a caller that splits the rows, and threads inside the call.
Most data sets have a single caller. In `busy`, eight callers ask at the same time; that is the case
to look at before using this in a server. The threaded variants need the extension.

## Time complexity

The same work for all variants: O(rows × width). The wall time is at best divided by the number of
free cores.

## Space complexity

The answers, and one stack for each thread while the call runs.

## Trade-offs

Why this is not recommended:

- **It competes with the callers' own threads for the same cores.** When several requests run in
  parallel already, inner threads add no computing power. They add starting, stopping and switching,
  and a request that uses many threads slows down its neighbours.
- The caller knows how busy the machine is; the function does not. Threads that belong to the caller
  (`native.parallel_batches`) are bounded in one place for the whole program. Inner threads multiply:
  eight callers with four threads each are thirty-two.
- For small inputs, starting threads costs more than the arithmetic.
- Where a single request is alone on the machine, the caller's threads reach about the same.

## Limitations

- At most 64 threads, one-dimensional buffers of doubles, and `ValueError` for everything else.
- The interpreter lock is released only if both buffers are views of `bytes`. With an `array`, other
  Python threads wait for the whole call.
- The call cannot be interrupted.
- If the system does not allow a thread to start, the call goes on with fewer. There is no message.

## Tests

`tests/experiments/native/inner_threads` compares every bit of the answers for many numbers of
threads, more threads than rows, one row and no rows, with several callers at once, with the
extension and without it.
