# Prewarm a cache after a restart

`caching.cache_prewarm`

## Problem

A restart empties a cache in memory. The first request for every key waits for it, all of them in
the same minute, and the source behind the cache gets the whole load at once. Filling the cache
before the service accepts requests avoids that, but then each start takes long.

## When to use it

- Few keys are asked for most of the time, and they are much the same before and after a restart.
- A miss costs much more than a hit: a slow query, a call to another service.
- The program runs on `asyncio` and keeps its cache in memory.

## Approach

Count which keys are used, and save the names of the most used ones now and then. After the next
start load them in the background, a few at a time, through the same function that serves a miss.

## Baseline implementation

[baseline.py](baseline.py) is a cache that is filled by its misses.

## Optimized implementation

[optimized.py](optimized.py), `Prewarmer`, for `asyncio`:

1. `used(key)` counts. The number of counted keys is bounded, and counts are halved after each
   periodic save, so that newer uses matter more.
2. `start()` returns at once. The list is read in a thread, then at most `max_keys` keys are loaded,
   `concurrency` at a time and `per_second` in a second. A key that fails or takes longer than
   `load_timeout` is skipped.
3. A missing, damaged, foreign or oversized list is an ordinary cold start.
4. The list is written to a temporary file in the same folder and then takes the place of the old
   one in one step. It holds keys, never values.
5. The old list is never overwritten before it was read, and its keys stay in the running for a
   while. A quick second restart does not lose them.
6. `aclose()` stops the loading, waits for its tasks and saves the list.

## Usage

```python
import asyncio
from velopt.caching import Prewarmer

cache = {}


async def load(key):  # the function that also serves a miss
    if key not in cache:
        cache[key] = f"value of {key}"  # a slow query
    return cache[key]


async def serve(requests):
    async with Prewarmer("warm-keys.json", load, max_keys=100, per_second=20) as warmer:
        for key in requests:
            warmer.used(key)
            await load(key)
        await warmer.finished()  # only to show the effect; a service does not wait


asyncio.run(serve(["news", "news", "prices"]))
cache.clear()  # a restart
asyncio.run(serve([]))
print(sorted(cache))
```

Call `used` where requests arrive and not inside `load`; otherwise loading a key would count as a
use of it.

Run the example with `velopt demo caching.cache_prewarm`.

## Benchmark

```bash
velopt bench caching.cache_prewarm --quick
```

Requests with a few popular keys arrive right after a restart, while the list is still being loaded.
The answers must be equal; what counts is how many requests had to wait for a load.

## Time complexity

O(1) for `used`, now and then O(n log n) for n counted keys when they are trimmed. Saving is
O(n log k) for the k keys that are kept.

## Space complexity

One counter for each of at most 10 × `max_keys` + 100 keys. No values.

## Trade-offs

- It loads some values that nobody will ask for, so the source gets more requests in total.
- If all keys are used equally often, or if requests come faster than the loading, most requests
  still wait. In the benchmark the gain shrinks as the number of different keys grows.
- If values may be kept outside the process, a shared or persistent cache makes this unnecessary.
- A request for a key that is just being loaded loads it a second time, unless `load` shares its
  work; see [single_flight](../single_flight/README.md).

## Limitations

- **Keys can be private.** The list is plain text. On Linux and macOS only its owner can read it;
  on Windows it gets the rights of its folder. Leave secrets out of keys.
- The list is a hint and no permission. `load` must check each key as it does for a request: an
  item may be gone, and somebody may have edited the file.
- Keys are text of at most 1000 characters; longer ones are ignored. Different versions of a
  program that use other keys should use another file.
- Processes that share a file replace each other's list; the last one wins. The file is always
  whole.
- A failed write is not an error: `save()` returns `False` and the old list stays. If the process is
  killed while writing, a temporary file can be left behind.
- One event loop, not thread-safe. `start()` a second time raises `RuntimeError`, wrong limits
  `ValueError`.

## Tests

`tests/caching/cache_prewarm` restarts a small service with a fake clock. It covers the bounds on
count, concurrency and rate, many kinds of damaged lists, failing and hanging loads, failed
writes, quick restarts, unusual keys and closing at every stage.
