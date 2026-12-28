# Waiting room

`concurrency.waiting_room`

## Problem

Under overload a service that accepts everybody serves nobody: all requests share the same
processors, connections or memory, all become slow, and many reach their timeout half way. The
work done until then is lost, and the clients try again.

## When to use it

- Requests are heavy, and only a few can run well at the same time.
- The load can be higher than what the service can do, at least for a while.
- Clients can be told something: a position, a time, or to come back later.

## Approach

Decide at the door. A few run, some wait in a line of limited length, and the rest hear "no" while
nothing has been spent on them yet.

## Baseline implementation

[baseline.py](baseline.py) lets every request in.

## Optimized implementation

[optimized.py](optimized.py):

1. `enter()` does not wait. It returns a `Place`, or raises `RoomFull` when the line is full.
2. With `start_within` it compares the estimated start with the time the caller has, and raises
   `StartTooLate` at once if it cannot work out.
3. `place.position` and `place.estimate` can be shown while waiting. The estimate is the position
   times the average duration, divided by the number of places.
4. `async with place` waits for the turn and measures the duration, which moves the average.
5. A caller that leaves, by `leave()`, a cancellation or a timeout, frees its place at once, and
   everybody behind it moves up.

## Usage

```python
import asyncio

from velopt.concurrency import RoomFull, StartTooLate, WaitingRoom

room = WaitingRoom(places=4, waiting=100, expected=2.0)


async def handle(request):
    try:
        place = room.enter(start_within=30)
    except (RoomFull, StartTooLate) as error:
        return f"503: {error}"
    if place.position:
        print(f"you are number {place.position}, about {place.estimate:.0f} s")
    async with place:
        return f"200: {request} done"


print(asyncio.run(handle("report")))
```

| Argument | Meaning |
|---|---|
| `places` | how many run at the same time |
| `waiting` | how many may stand in line |
| `expected` | first guess of the seconds one request takes; default 1 |
| `start_within` | of `enter`: seconds the caller can wait for the start |
| `clock` | measures durations; for tests |

## Benchmark

```bash
velopt bench concurrency.waiting_room --quick
```

A simulated machine gets twice the load it can do, from clients that give up after ten seconds.
Every answer must be right. Compare how many requests finish, how many fail half way, and how much
work was wasted.

## Time complexity

O(1) to enter and to leave a running place. `position` and leaving the line early look through
the line: O(`waiting`).

## Space complexity

O(`places` + `waiting`).

## Trade-offs

- It refuses requests that would have been accepted, perhaps wrongly: the estimate is an average,
  and one long request makes it wrong.
- Below its capacity it adds a little bookkeeping and nothing else.
- A line does not add capacity. If the load stays too high, the answer is still more machines or
  less work.

## Limitations

- The estimate knows nothing about the requests themselves and does not count how long the running
  ones have been at it. Where sizes differ a lot, it is a rough guide.
- A place from `enter` that is neither used nor given back is lost. Go straight into `async with`,
  or call `leave()`.
- `leave()` on a place that another task waits for wakes that task with `CancelledError`.
- A place that was let in is not watched. A timeout for the work itself is your own.
- `ValueError` for numbers that make no sense; `RuntimeError` if a place is used twice.
- For one event loop and one process. It is not thread-safe.

## Tests

`tests/concurrency/waiting_room` covers order, positions and estimates with a hand-made clock,
both refusals, leaving in every state, turns that come at the same moment as a cancellation or a
timeout, and random traffic.
