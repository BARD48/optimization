# Serve the old value while a new one is loaded

`caching.stale_while_refresh`

## Problem

A cached value has one lifetime. When it ends, the next callers all wait until the value is loaded
again. With steady traffic that is a delay at regular intervals, and if the source is down in that
moment, all of them fail although a perfectly usable value was there a second ago.

## When to use it

- One value is read often and loaded slowly: settings, a list of models, exchange rates, a key
  set.
- A slightly old value is acceptable, up to a limit you can name.
- The program runs on `asyncio`.

## Approach

Split the lifetime in two. While the value is fresh, return it. When it is older but still
allowed, return it as well, and start one load in the background. Only when it is older than the
hard limit do callers wait.

## Baseline implementation

[baseline.py](baseline.py) has one lifetime. After it, one caller loads under a lock and the
others wait for the lock.

## Optimized implementation

[optimized.py](optimized.py):

1. `get()` compares the value's age with `fresh_for` and `max_age`. The age counts from the start
   of the load, because what was read may have changed since then.
2. At most one load runs, in a task that belongs to the object and not to a caller. A caller that
   is cancelled does not stop it.
3. If a background load fails, the old value stays in use until `max_age`. The exception is kept
   in `last_error`, and the next attempt waits `retry_after` seconds, so a source that is down is
   not called for every request.
4. Past `max_age` the old value is dropped, callers wait, and an error reaches them.
5. `refresh()` is for a known change. A load that is already running may have read the old state,
   so `refresh()` waits for it and then loads once more.
6. `aclose()`, or the end of `async with`, cancels a running load and waits for its end.

## Usage

```python
import asyncio
from velopt.caching import RefreshingValue


async def load_settings():
    await asyncio.sleep(0.01)  # a query
    return {"page_size": 20}


async def main():
    async with RefreshingValue(load_settings, fresh_for=30, max_age=300) as settings:
        first = await settings.get()  # waits, there is nothing yet
        again = await settings.get()  # at once
        newest = await settings.refresh()  # after a change you know about
        return first, again, newest


print(asyncio.run(main()))
```

## Benchmark

```bash
velopt bench caching.stale_while_refresh --quick
```

Twenty callers a second read a value over many lifetimes, on a clock moved by the benchmark. The
answers must be equal; what is compared is how many callers had to wait for a load.

## Time complexity

`get` is O(1) while the value is younger than `max_age`. The number of loads depends on
`fresh_for`, not on the number of callers.

## Space complexity

One value, and a second one for the moment in which the new one replaces it. If two do not fit in
memory, see [release_before_rebuild](../release_before_rebuild/README.md).

## Trade-offs

- Callers can get a value that is up to `max_age` old. If they must see each change at once, check
  the source instead: see [change_stamp](../change_stamp/README.md).
- Loads happen earlier than strictly necessary, so there can be more of them than with one long
  lifetime.
- With rare traffic it brings nothing: the value is past `max_age` at each call, and each caller
  waits.

## Limitations

- For data that forbids something, such as a block list or an off switch, dropping the old value at
  `max_age` can be the wrong thing. Set `max_age=math.inf`: the last value read successfully stays,
  and `get()` still raises if there never was one. Watch `last_error`.
- Nothing is loaded without a caller; there is no timer. The first `get()` after a long pause
  waits.
- Every caller gets the same object. Do not change it in place.
- `get()` raises what `load` raised if no usable value is left, and `RuntimeError` after
  `aclose()`. Wrong ages are a `ValueError`.
- A `load` that never returns blocks later refreshes, and callers past `max_age` get what the
  running load returns, however long it took. Give `load` a timeout of its own.
- One event loop, not thread-safe.

## Tests

`tests/caching/stale_while_refresh` moves a fake clock through all phases and covers the exact
limits, one load for many callers, failures before and after the hard limit, the pause between
attempts, `refresh()` during a load, cancelled callers and closing during a load.
