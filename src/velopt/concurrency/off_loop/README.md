# Heavy work off the event loop

`concurrency.off_loop`

## Problem

One coroutine hashes a large file, compresses an answer or walks through a big table. That is a
plain function call, so the event loop runs nothing else until it returns: other requests wait,
timeouts fire late, health checks fail. `asyncio.to_thread` is the usual cure, but it shares one
default pool with everything else, its queue has no limit, and for pure Python work it helps much
less than expected.

## When to use it

- An async service does work that takes more than a few milliseconds of CPU at a time.
- The work can be written as a function call with arguments and a result.

## Approach

Ask what the function does with the interpreter lock.

| The work | Pool | Why |
|---|---|---|
| `hashlib`, `zlib`, compression, C code on large buffers | `"thread"` | the lock is released |
| loops in pure Python | `"process"` | a thread would compete with the loop for the lock |

Give this work a pool of its own, with a fixed number of workers and a limit on waiting callers.

## Baseline implementation

[baseline.py](baseline.py) calls the function directly inside the coroutine.

## Optimized implementation

[optimized.py](optimized.py):

1. A caller waits on the loop, not in the pool's queue, until a worker is free. If too many wait
   already, it gets `HeavyPoolBusy` at once.
2. The function goes to a worker. Its result or its error comes back to the caller.
3. The place belongs to the job, not to the caller. If the caller is cancelled while the function
   runs, the worker still counts as taken until the function returns.

## Usage

```python
import asyncio
import hashlib
from velopt.concurrency import HeavyPool, run_heavy


async def main():
    async with HeavyPool("thread", workers=2, max_waiting=50) as pool:
        block = b"x" * 1_000_000
        digest = await run_heavy(hashlib.sha256, block, pool=pool)
        print(digest.hexdigest()[:16])


asyncio.run(main())
```

For pure Python use `HeavyPool("process", workers=2)`: function, arguments and result are then
pickled, and the script needs `if __name__ == "__main__":`. Make the pool once, at the start of the
service. Run the example with `velopt demo concurrency.off_loop`.

## Benchmark

```bash
velopt bench concurrency.off_loop --quick
```

The same hashing and pure Python jobs run on the loop, all in threads, and in the pool that fits.
All results are compared. `longest_gap_ms` is the longest time in which a second task could not run.

## Time complexity

That of the function, plus one hand-over to a thread, or pickling to a process and back: O(size of
arguments and result).

## Space complexity

O(workers + waiting callers). Each process is a complete interpreter with its imports; arguments
and results exist twice for a moment.

## Trade-offs

- A single job does not get faster. The gain is that the loop goes on, and that several jobs can
  run at the same time.
- For work of well under a millisecond the hand-over costs more than the work: call it directly, or
  put many pieces into one job.
- Threads for pure Python keep the loop alive, but it has to wait for the lock again and again. On a
  build of Python without the global lock, threads are the better choice for everything.
- Processes are slow to start and expensive to feed. Send a path or a key instead of the data.

## Limitations

- A running function cannot be stopped. It finishes for nobody when its caller was cancelled.
- One pool belongs to one event loop. `run_heavy` is a coroutine and not for other threads.
- If a worker process dies, all its callers get `BrokenProcessPool`, and the pool is unusable: make
  a new one.
- Context variables are visible in threads, not in processes.
- After `close`, calls raise `RuntimeError`. `async with` waits for running functions.

## Tests

`tests/concurrency/off_loop` proves that the loop runs during a job, compares results with direct
calls in threads and in a process, and covers errors, both limits, cancellation before and during
the work, a loop that ends before its job, context variables and closing.
