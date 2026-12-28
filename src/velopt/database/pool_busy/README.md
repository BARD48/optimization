# Busy is not down

`database.pool_busy`

## Problem

Every connection of the pool is in use and more callers arrive. Without a time limit they wait for
ever, and the program looks frozen. With one they get a timeout, which looks exactly like a server
that does not answer: clients retry at once, health checks fail, and somebody restarts a program
that was only popular.

## When to use it

- Peaks above the size of the pool are normal and short.
- Callers can come back later: web requests, queue workers, other services.
- Alarms should mean a failure and not a queue.

## Approach

Limit the wait. When it is over, look at the time of the last success. If the pool gave out a
connection or finished some work a short while ago, it is full but alive: answer "busy" and say when
to try again. If nothing has worked for a long time, the server is down: that is a failure.

## Baseline implementation

[baseline.py](baseline.py) puts a time limit around the checkout and raises `TimeoutError` in every
case.

## Optimized implementation

[optimized.py](optimized.py):

- `LastSuccess` keeps one number for each pool: when it was last known to work.
- `acquire_or_busy` waits at most `wait` seconds. Then it raises `Busy(retry_after)` or `Down`.
- The pool's own errors, and time limits set by the caller, pass through unchanged.

It takes the function that opens the pool's own block, so it works with any async pool, and the pool
still decides about order.

## Usage

```python
import asyncio
from contextlib import asynccontextmanager

from velopt.database import Busy, LastSuccess, acquire_or_busy

one_place = asyncio.Semaphore(1)
last_success = LastSuccess()  # one for each pool


@asynccontextmanager
async def connection():  # with a real pool: pass pool.connection
    async with one_place:
        yield "connection"


async def main():
    async with acquire_or_busy(connection, last_success, wait=0.05) as first:
        print(first)
        try:
            async with acquire_or_busy(connection, last_success, wait=0.05, retry_after=2):
                print("never reached")
        except Busy as error:
            print(f"Retry-After: {error.retry_after}")


asyncio.run(main())
```

Run the example with `velopt demo database.pool_busy`.

## Benchmark

```bash
velopt bench database.pool_busy --quick
```

The same callers meet a free pool, a full one, and one in which nothing works any more. Who is
served and who is refused must be equal. `said_busy` and `said_down` count what the refused callers
were told.

## Time complexity

O(1) in addition to the pool's own checkout.

## Space complexity

One number for each pool.

## Trade-offs

- It is not faster. It turns waiting into an answer that callers can act on.
- A limit that is too short refuses work that would have been done a moment later. Start with what a
  user would wait.
- For batch work that has no user, waiting in the queue without a limit may be right.

## Limitations

- `down_after` must be longer than the longest work done with a connection, or a full pool of long
  jobs counts as down.
- A pool that still hands out dead connections looks alive, so `Down` can come up to `down_after`
  later than the failure.
- `retry_after` is a constant that you choose. Add some randomness on the client, or all come back
  together.
- Cancel safety and order come from the pool's block; the pools of the usual libraries give both.
- For one event loop. `LastSuccess` is a single assignment and can also be read from other threads.

## Tests

`tests/database/pool_busy` uses a clock of its own to test both sides of the limit, and covers long
work, failed work, order, callers that give up or are cancelled, the pool's own errors, and a time
limit of the caller around it.
