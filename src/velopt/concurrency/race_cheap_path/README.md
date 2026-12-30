# Race a cheap path

`concurrency.race_cheap_path`

## Problem

There is a shortcut that is often right: an old index, a guess, a smaller search. Trying it first
adds its time to every case in which it was wrong, so it is often left out altogether, and then
everybody waits for the full way.

## When to use it

- The result of the shortcut can be checked quickly and with certainty.
- The full way takes clearly longer, and waiting matters more than the extra work.
- Both ways only read, or a cancelled full way leaves nothing behind.

## Approach

Start both. Take the result of the shortcut if it is verified before the full way has ended.
Otherwise take the full result, which has lost no time.

## Baseline implementation

[baseline.py](baseline.py) runs the shortcut, checks it and then runs the full way if it must.

## Optimized implementation

[optimized.py](optimized.py):

1. Starts the shortcut together with its check, and the full way, as two tasks.
2. Returns the first of: a verified result of the shortcut, or a result of the full way.
3. If one of them fails, waits for the other. The error of the full way is raised only when the
   shortcut is of no use either.
4. Cancels the loser once, waits for its cleanup, and looks at its error.

## Usage

```python
import asyncio

from velopt.concurrency import race_verified

names = {7: "seven"}


async def from_old_index():
    return 7


async def full_search():
    await asyncio.sleep(0.05)
    return 7


async def main():
    found = await race_verified(from_old_index, full_search, lambda key: names.get(key) == "seven")
    print(found)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `cheap` | function without arguments that returns an awaitable; may be wrong or fail |
| `full` | the same, always right |
| `verify` | plain function: may this result of `cheap` be used? |

## Benchmark

```bash
velopt bench concurrency.race_cheap_path --quick
```

Lookups in simulated time with a shortcut that is right in 6 of 10 cases, against trying it first
and against never trying it. The answers are the same. `full_started` is the price.

## Time complexity

The time of the faster useful way. Trying one after the other takes the time of both on a miss.

## Space complexity

O(1): two tasks.

## Trade-offs

- The full way is started every time. If its cost matters more than the wait (paid calls, a busy
  database), try the shortcut first.
- If the shortcut nearly always works, starting the full way is wasted work.
- If both are quick, two tasks cost more than they save.

## Limitations

- It is only as right as `verify`. A check that says yes too easily lets wrong results through.
- The shortcut can be "the material of the previous turn already answers this". Then let it quote
  its support and accept it only if the quote occurs literally in that material. A literal quote
  does not show that the material is still current: limit its age and the number of reuses in a
  row (`caching.reuse_streak_cap`).
- `verify` runs on the event loop and must not block. If the check needs I/O, do it inside `cheap`.
- The loser is cancelled, but work that it has already handed to a server or a thread goes on
  there.
- The call returns after the cleanup of the loser. A loser that ignores its cancellation delays
  it.
- When the caller is cancelled, both are ended before the cancellation continues.

## Tests

`tests/concurrency/race_cheap_path` covers each order in which the two can end, fail or be refused,
results that end at the same moment, cancellation, and that no task is left.
