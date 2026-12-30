# Shielded acquire and release

`concurrency.shielded_acquire`

## Problem

`resource = await pool.acquire()` can be cancelled after the other side has granted the resource
and before your code holds it. The `finally` that would give it back has not been entered yet. A
cancellation during `await release(...)` stops the release half way. Timeouts cancel, so under
load a pool or a set of leases slowly drains.

## When to use it

- Acquiring has more than one step: a connection with a handshake, a lease, a remote lock, a row
  that marks a job as taken.
- Callers are cancelled in normal operation, by timeouts or by clients that leave.
- The library you use does not promise to be safe when it is cancelled.

## Approach

Never interrupt the acquire or the release. Let each run to its end, look at what came out, put
right what is no longer wanted, and only then let the cancellation continue.

## Baseline implementation

[baseline.py](baseline.py) is the common pattern: `await acquire()`, then `try` and `finally`.

## Optimized implementation

[optimized.py](optimized.py):

1. Runs `acquire()` as a task and waits for it with `asyncio.wait`, which does not pass a
   cancellation on to the task.
2. If the caller was cancelled meanwhile, calls `release` with whatever was granted, waits for
   that too, and raises the cancellation. The body does not run.
3. Runs `release` in the same way after the body, however the body ended.
4. Takes further cancellations while waiting without stopping early.

## Usage

```python
import asyncio

from velopt.concurrency import acquire_safely


class Pool:
    def __init__(self):
        self.free = ["first", "second"]

    async def get(self):
        await asyncio.sleep(0)
        return self.free.pop()

    async def put(self, connection):
        await asyncio.sleep(0)
        self.free.append(connection)


async def main():
    pool = Pool()
    async with acquire_safely(pool.get, pool.put) as connection:
        print("using", connection)
    print("free again:", len(pool.free))


asyncio.run(main())
```

Use a lambda for arguments: `acquire_safely(lambda: pool.get(timeout=5), pool.put)`.

## Benchmark

```bash
velopt bench concurrency.shielded_acquire --quick
```

Many workers lease something in several steps and 8 of 20 are cancelled, each group one step later
than the last. The workers that are not cancelled finish alike. `leaked` counts leases that nobody
gave back.

## Time complexity

O(1): two additional tasks for each use.

## Space complexity

O(1).

## Trade-offs

- Two tasks for each use cost more than two plain awaits. Do not wrap an acquire that has a
  single step and no way to lose anything, such as `asyncio.Lock` or `asyncio.Semaphore`: these
  are safe already.
- A cancelled caller has to wait until the acquire has ended. If that can take long, put a timeout
  inside `acquire`.

## Limitations

- `acquire` and `release` run in tasks of their own. A resource that must be released by the
  task that took it, or context variables set in `acquire` for the body, do not work this way.
- If `release` raises, the resource is as lost as before. The error is raised, or is the
  `__cause__` of the cancellation.
- If the event loop itself is stopped, nothing can run to its end.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/shielded_acquire` cancels a worker at every single step, once and twice, and
checks that nothing stays taken. It also covers errors on both sides, errors in the body and
timeouts.
