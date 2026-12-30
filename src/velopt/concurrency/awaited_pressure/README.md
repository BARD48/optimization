# Pressure from those who are awaited

`concurrency.awaited_pressure`

## Problem

"Someone is waiting for the quota" is a common signal: a limiter shrinks the bulk work, a job steps
aside until the line is empty. But the bulk work itself waits for the same quota. It sees its own
waiting, takes it for a held-up user, and slows down although nobody is there. In the worst case
every worker is waiting for another one to stop waiting.

## When to use it

- A number of waiting calls drives a limit, a priority or a decision to yield.
- Both live requests and background work wait in the same place.

## Approach

Ask one more question about each wait: does anybody wait for the one who waits? Count the two kinds
apart, and let only the awaited ones be pressure.

## Baseline implementation

[baseline.py](baseline.py) is one counter of waiting calls.

## Optimized implementation

[optimized.py](optimized.py):

1. `with background_work() as work:` marks a piece of work that nobody waits for. The mark is kept
   in the context, so tasks started in the block carry it as well, and the code that waits deep
   inside does not have to know about it.
2. `with ledger.waiting():` surrounds each wait and adds it to `ledger.awaited` or
   `ledger.unawaited`. Without a mark a wait is awaited.
3. `work.promote()` says that somebody waits for this piece now. The waits it has at this moment
   change sides, and later ones are awaited from the start.
4. `waiting(awaited=True)` or `waiting(awaited=False)` decides for a single wait.

## Usage

```python
import asyncio

from velopt.concurrency import WaitLedger, background_work

ledger = WaitLedger()


async def call(quota):
    with ledger.waiting():  # only the wait, not the call
        await quota.acquire()
    try:
        await asyncio.sleep(0.01)
    finally:
        quota.release()


async def rebuild(quota):
    with background_work():
        for _ in range(5):
            while ledger.awaited:  # a user waits: step aside
                await asyncio.sleep(0.01)
            await call(quota)


async def main():
    quota = asyncio.Semaphore(1)
    await asyncio.gather(rebuild(quota), rebuild(quota), call(quota))
    print(ledger.awaited, ledger.unawaited)


asyncio.run(main())
```

As the pressure of `concurrency.yield_to_foreground`: `pressure=lambda: min(1, ledger.awaited / 10)`.

## Benchmark

```bash
velopt bench concurrency.awaited_pressure --quick
```

A simulated bulk job under `concurrency.yield_to_foreground`, whose pressure is the number of
waiting calls, next to requests that use the same quota. Compare when the bulk job is done and how
long the requests wait.

## Time complexity

O(1) for each wait. A promotion is O(ledgers in which the work is waiting).

## Space complexity

Two numbers for each ledger, and one for each piece of background work and ledger it waits in.

## Trade-offs

- Bulk work that no longer slows itself down uses more of the quota, so a request that arrives finds
  it busy more often and may wait somewhat longer than behind a job that throttles itself by
  mistake. If that matters, keep slots free with `concurrency.reserved_slots`.
- If only live requests ever wait in the place, one counter is enough.

## Limitations

- What is not marked counts as awaited. A forgotten mark brings back the old behaviour, a wrong one
  hides a waiting user.
- A new `threading.Thread` starts with an empty context: open `background_work` inside of it.
  `asyncio` tasks and `asyncio.to_thread` copy the context.
- Do not keep `background_work` open across a `yield` of a generator; the context would leak into
  its consumer.
- A promotion cannot be taken back. Promoting work that has ended does nothing.
- An error or a cancellation inside `waiting` takes the wait off the books and is passed on.
- Thread-safe. The counters are for one process.

## Tests

`tests/concurrency/awaited_pressure` compares both counters with a literal count on random waits and
promotions, and covers nested work, several ledgers, tasks, threads, errors, cancellation and that
yielding workers do not hold each other up.
