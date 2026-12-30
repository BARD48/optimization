# Refresh in idle moments

`caching.idle_refresh`

## Problem

Cached values have a maximum age. When a popular one reaches it, the next caller waits for a new
one. This happens again and again for exactly those values that are asked for most, and mostly while
the system is busy.

## When to use it

- Loading takes long enough to be noticed, and values must not be older than a given age.
- The load of the system goes up and down, and it can tell when it has little to do.
- A small part of the entries gets most of the requests.

If a value may be used beyond its age while a new one is loaded, `caching.stale_while_refresh` is
simpler.

## Approach

In quiet moments, look for entries that are past half of their life and were used since they were
loaded. Load the most worthwhile ones again, a few at a time, and stop as soon as work arrives.

## Baseline implementation

[baseline.py](baseline.py) loads a value when somebody asks and the old one is too old.

## Optimized implementation

[optimized.py](optimized.py):

1. `get` returns a value that is young enough and counts the use. Otherwise it loads, and callers
   that come meanwhile share this load.
2. A round, by default once a second, collects the entries that are old enough and were used since
   their last load. An entry that nobody uses is loaded ahead of time once at most and then ends.
3. They are ordered by uses times age, and up to `per_round` of them are loaded one by one, as long
   as `is_idle()` says yes.
4. A value loaded ahead takes the place of the old one when it is there. If the load fails, the old
   one stays until its own end.

## Usage

```python
import asyncio

from velopt.caching import IdleRefresher


async def main():
    async def load(key):
        return f"page {key}"

    requests_running = 0
    async with IdleRefresher(load, is_idle=lambda: requests_running == 0, lifetime=60) as pages:
        assert await pages.get("home") == "page home"
        assert await pages.get("home") == "page home"  # no second load


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `is_idle` | cheap function that says whether there is time for extra work |
| `lifetime` | seconds after which a value must not be used any more |
| `refresh_after` | age from which on a value may be loaded ahead; default: half of `lifetime` |
| `per_round`, `every` | how many values a round loads at most, and the seconds between rounds |
| `max_entries` | the least recently used entry goes first; default 1000 |

## Benchmark

```bash
velopt bench caching.idle_refresh --quick
```

An hour of requests is replayed on a made-up clock: twenty busy seconds in every minute, then forty
quiet ones. All answers must be right. `callers_waited` counts the requests that had to wait for a
load, `loads` what the source had to deliver.

## Time complexity

O(1) for `get`. A round looks at all n entries, O(n), and loads at most `per_round` of them.

## Space complexity

O(n) for at most `max_entries` entries.

## Trade-offs

- The source is asked more often, because values are replaced before they have to be. It pays if
  those extra loads really cost nothing in quiet moments, for the source as well.
- Without quiet moments it does nothing, and callers wait as usual.
- Entries that are used rarely end as before. That is intended.
- With thousands of entries, looking at all of them every second is work of its own; raise `every`.

## Limitations

- The first request for a key always waits.
- `is_idle` decides everything. If it only looks at this process, another one may be busy.
- A load that has begun goes on when work arrives. Keep loads short, or give them a timeout.
- After a failed load ahead of time, the exception is in `last_error`, and the key waits for its
  next use. An exception in a load that a caller waits for goes to that caller.
- An exception of `is_idle` is kept in `last_error` too and ends only that round.
- `aclose` cancels all loads; callers that wait for one get a `RuntimeError`, as does `get`
  afterwards.
- For one event loop; not thread-safe. `ValueError` for impossible settings.

## Tests

`tests/caching/idle_refresh` uses a made-up clock and covers the choice and the order of entries,
the stop when work arrives, one load for a key, failures, cancelled callers, closing during a load,
the bound, and that no task is left behind.
