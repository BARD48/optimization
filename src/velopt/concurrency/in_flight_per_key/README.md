# In-flight limit for each key

`concurrency.in_flight_per_key`

## Problem

A service limits how many requests run at the same time and lets the others wait. One user opens a
page that sends a hundred requests, or a script without a pause. These requests take all slots and
the whole waiting line, and everybody else is slow, although the service is within its limit.

## When to use it

- Many users, customers or keys share a limited service.
- Some of them send many requests at once, by mistake or on purpose.
- A refusal with "try again in a moment" is acceptable for the one who sends too much.

## Approach

Count the requests of each user from the moment they arrive to the moment they are answered, the
waiting time included. A user who has a few under way gets an immediate refusal for the next one.
That keeps the waiting line short and mixed, and it tells the sender to slow down.

## Baseline implementation

[baseline.py](baseline.py) admits everybody. Only the global semaphore behind it limits anything.

## Optimized implementation

[optimized.py](optimized.py) is a dictionary of counters under a lock:

1. `admit(key)` adds one, or raises `TooManyInFlight` if the key is at its limit. It never waits.
2. The end of the `with` block takes the one away, after an error or a cancellation as well.
3. A counter that reaches zero is removed, so the table holds only users with requests under way.

The order matters: first the user's limit, inside it the global one. The other way round, a request
would wait for a slot first and be refused only after that.

## Usage

```python
import asyncio
from velopt.concurrency import PerKeyLimit, TooManyInFlight

per_user = PerKeyLimit(2, retry_after=1.0)


async def handle(user, slots):
    try:
        with per_user.admit(user):
            async with slots:
                await asyncio.sleep(0)
                return 200
    except TooManyInFlight as refusal:
        return f"429, Retry-After: {refusal.retry_after:g}"


async def main():
    slots = asyncio.Semaphore(10)
    print(await asyncio.gather(*(handle(user, slots) for user in ("anna", "anna", "anna", "ben"))))


asyncio.run(main())
```

Run the example with `velopt demo concurrency.in_flight_per_key`.

## Benchmark

```bash
velopt bench concurrency.in_flight_per_key --quick
```

A greedy client sends without waiting for answers, quiet ones send one request each. Refused
requests come again after the pause they are told, so both variants serve the same requests. Waits
of the quiet clients are counted in turns of the event loop.

## Time complexity

O(1) to admit and to leave.

## Space complexity

O(keys with requests under way).

## Trade-offs

- The greedy client finishes later, even if nobody else needs the service at that moment. A fair
  queue (`FairQueue` in this package) refuses nobody and uses idle slots, but lets the line grow.
- Refusals cause retries. If clients ignore the hint and come back at once, the refusals themselves
  become load.
- A legitimate burst, such as a page with many images, needs a limit that is large enough for it.
- If the key names a remote destination, give its place back while a claimed item does slow local
  work: end the `with` block around the remote call only. Another call needs a new place, which
  can be refused.

## Limitations

- It limits requests at the same time, not requests per minute. A fast sender with short requests
  can still send many.
- `retry_after` is the fixed value you set, not a prediction.
- `TooManyInFlight` (a `RuntimeError`) carries `key`, `limit` and `retry_after`.
- One process. Several processes each count for themselves.
- A key must be something the sender cannot change at will: a login, not a header.
- Safe to use from threads and from coroutines; `admit` holds its lock only for a moment.

## Tests

`tests/concurrency/in_flight_per_key` checks the refusal and its hint, that waiting requests count,
release after errors and after cancellation while waiting and running, the limit under many threads,
and that the table is empty at the end.
