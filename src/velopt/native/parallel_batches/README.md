# CPU work in threads that really run in parallel

`native.parallel_batches`

## Problem

A program gives CPU work to a thread pool and it does not get faster. The interpreter lock lets one
thread at a time run Python code, so the threads take turns and pay for switching between them.

## When to use it

- The work comes in batches that take a millisecond or more each.
- There is a compiled function that releases the interpreter lock for most of its time: the
  extension of this package, compression or hashing in the standard library, your own code.
- The machine has more than one core to spare.

## Approach

Put threads only around code that leaves the lock. Everything else, including batches the compiled
code declines, runs in the calling thread. Where there is no such code, do not start threads at all.

## Baseline implementation

[baseline.py](baseline.py) maps a Python function over the batches with a `ThreadPoolExecutor`.

## Optimized implementation

[optimized.py](optimized.py): `map_batches(native, python, batches, workers=None)`

1. starts at most `workers` threads, and no more than there are batches;
2. runs `native` for each batch and collects the answers in the order of the batches;
3. answers a batch with `python` in the calling thread if `native` returned `None`;
4. on the first failure, drops what has not started, waits for what is running, and raises a
   `BatchError` that carries the index and the original exception;
5. runs `python` in a row, without threads, if `native` is `None`.

## Usage

```python
import zlib

from velopt.native import BatchError, map_batches

pages = [bytes([n]) * 50_000 for n in range(4)]
# zlib is compiled code that releases the interpreter lock.
packed = map_batches(zlib.compress, zlib.compress, pages, workers=2)
assert [zlib.decompress(page) for page in packed] == pages

try:
    map_batches(zlib.decompress, zlib.decompress, [packed[0], b"damaged"], workers=2)
except BatchError as error:
    print(error.index, repr(error.__cause__))
```

A function of the extension is found with `native_function`, which returns `None` where the
extension is missing: `map_batches(native_function("parse_vectors"), slow_parse, answers)`.

| Argument | Meaning |
|---|---|
| `native` | function of one batch that works without the lock, or `None` |
| `python` | function that can answer every batch |
| `batches` | any iterable; it is read completely first |
| `workers` | most threads at a time; default: the cores of this process, at most 32 |

Run the example with `velopt demo native.parallel_batches`.

## Benchmark

```bash
velopt bench native.parallel_batches --quick
```

Compares threads over Python code, Python code in a row, native calls in a row, and native calls in
four threads. Look at wall time and CPU time together: threads shorten the first and not the second.
The native variants need the extension.

## Time complexity

The same work as in a row. The wall time is at best the work divided by the number of workers, and
at least the longest batch.

## Space complexity

All batches and all answers are in memory. Each running call needs its own working memory, so the
peak grows with the number of workers.

## Trade-offs

- Every native call still needs the lock to turn its result into Python objects. If results are
  large and the computation short, that part decides, and more workers do not help.
- Many small batches cost more in hand-over than they gain. Make batches larger first; see
  `native.coarse_call`.
- Threads take cores from other work on the same machine. In a server that already uses all cores,
  the total does not change, only who waits.
- Processes also run in parallel and need no compiled code, but inputs and results are copied
  between them.

## Limitations

- Whether `native` really releases the lock cannot be checked here. If it does not, the threads take
  turns as before.
- `native` must be safe to call from several threads at once. `python` is never called by two.
- `BatchError` is raised for the first failing batch in order; later failures are not reported.
- Running native calls are waited for, also after Ctrl+C.
- On a Python build without the interpreter lock, a plain thread pool over Python code does the
  same.

## Tests

`tests/native/parallel_batches` checks order, declined batches, the bound on threads, errors with
their index, interruption, and that no thread is left. With the extension it also proves that the
lock is released: another Python thread counts while one long native call runs, and cannot count
during a call that keeps the lock.
