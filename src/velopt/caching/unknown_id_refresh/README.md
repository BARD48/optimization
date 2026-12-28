# Reload on an unknown id

`caching.unknown_id_refresh`

## Problem

Signatures are checked with a set of keys that the issuer rotates. A service that reloads the set on
a timer refuses valid requests from the moment of a rotation until its timer fires. A service that
reloads for each id it does not know lets anybody start as many reloads as they like, by inventing
ids.

## When to use it

- A set of keys, certificates or codes is published as a whole, and every request names the one it
  needs by an id.
- The set changes seldom, and requests may come from people you do not trust.

## Approach

An id that is not in the set is the best sign that the set is old, so it starts a reload. After a
reload the next one has to wait for a pause, whatever is asked for in the meantime.

## Baseline implementation

[baseline.py](baseline.py) has both usual ways: `TimedKeys` reloads when the set is old, and
`EagerKeys` also for each unknown id. The benchmark uses `EagerKeys`, because only that one accepts
every valid request.

## Optimized implementation

[optimized.py](optimized.py), `RotatingKeys`, for `asyncio`:

1. A known id is answered from memory.
2. An unknown id starts a reload if the last one began at least `pause` seconds ago. Everybody who
   needs a load at that time waits for the same one. Otherwise the answer is `UnknownKey`, with the
   time after which asking again makes sense.
3. A set older than `refresh_after` is reloaded in the background, so that removed ids disappear
   although nobody asks for an unknown one.
4. If a load fails, the old set stays, and the next attempt may start after `retry_after` seconds.
5. A set older than `max_age` is not used any more, even if the source is down. So an id that the
   source has withdrawn cannot live longer than that.
6. Unknown ids are not stored, so inventing them does not fill the memory.

## Usage

```python
import asyncio
from velopt.caching import RotatingKeys, UnknownKey


async def load():
    return {"2030-01": "public key 1", "2030-02": "public key 2"}  # ask the issuer here


async def main():
    async with RotatingKeys(load, pause=30, refresh_after=300, max_age=3600) as keys:
        print(await keys.get("2030-02"))
        try:
            await keys.get("invented")
        except UnknownKey as error:
            print(f"{error}; the set may be loaded again in {error.retry_after:.0f} s")


asyncio.run(main())
```

Run the example with `velopt demo caching.unknown_id_refresh`.

## Benchmark

```bash
velopt bench caching.unknown_id_refresh --quick
```

Requests over several rotations, some of them with invented ids, on a clock moved by the benchmark.
Both variants must accept and refuse the same requests; what counts is the number of loads.

## Time complexity

O(1) for a known id. The number of loads is at most the running time divided by `pause`, or by
`retry_after` while the source fails, whatever the requests contain.

## Space complexity

One set of keys, and a second one while it is being replaced.

## Trade-offs

- Somebody who invents ids can use up the reload just before a rotation. A new key is then unknown
  for up to `pause` seconds. Publish new keys at least that long before you sign with them, which is
  good practice anyway.
- A longer `max_age` survives a longer outage of the source, and lets a withdrawn key live longer.
- If the source offers to look up a single id and you trust those who ask, that is simpler.

## Limitations

- The first caller and those past `max_age` wait for the load. `load_timeout` limits it.
- `get` raises `UnknownKey` (a `LookupError`), `KeysUnavailable` with the last error as `__cause__`
  when there is no usable set, and `RuntimeError` after `aclose()`.
- Ids must be hashable. If they come from a request, check first that they are text.
- Ids are compared as they are. Finding a key says nothing about whether the request is genuine;
  the signature still has to be checked.
- Each process has its own set and its own pause.
- One event loop, not thread-safe.

## Tests

`tests/caching/unknown_id_refresh` moves a fake clock through rotations, floods of invented ids and
outages. It counts loads and covers shared loads, cancelled callers, removed ids, the exact limits,
a hanging source and closing.
