# Remember what does not exist

`caching.negative_cache`

## Problem

A cache of found values does nothing for a key that has no value. An address with a typing error,
a deleted user, an optional setting: each request for it goes to the source, for ever, and finds
nothing again.

## When to use it

- Requests for missing things are frequent: optional settings, old links, names that are tried in
  order.
- Asking the source costs a query or a network call.
- It is acceptable that something created elsewhere is not seen for a few seconds.

## Approach

Store the absence as an entry of its own kind, with a short lifetime and a separate limit. Let the
loader say clearly that something does not exist, so that a failure is never mistaken for it.

## Baseline implementation

[baseline.py](baseline.py) caches the values it finds. For a missing key it calls the loader each
time.

## Optimized implementation

[optimized.py](optimized.py):

1. The loader raises `Absent` when the source has no such thing. Only this is remembered. A
   timeout or any other error passes through and leaves no trace.
2. Absences have a lifetime and a limit of their own. A flood of requests for made-up keys pushes
   out other absences, never found values.
3. `set()` stores a new value and removes the absence, so whoever creates something sees it at
   once.
4. A load that was already running when `set()` or `forget()` was called has read an older state.
   Its result is returned to its caller but not stored.

## Usage

```python
from velopt.caching import NegativeCache
from velopt.caching.negative_cache import Absent

users = {"ada": {"id": 1}}
cache = NegativeCache(ttl=600, absent_ttl=20, max_absent=5000)


def load_user(name):
    if name not in users:  # a query that returned no row
        raise Absent(name)
    return users[name]


assert cache.get("ada", lambda: load_user("ada")) == {"id": 1}
try:
    cache.get("bob", lambda: load_user("bob"))
except Absent:
    print("there is no bob, and the next call will not ask the source")

users["bob"] = {"id": 2}
cache.set("bob", users["bob"])  # part of creating a user
assert cache.get("bob", lambda: load_user("bob")) == {"id": 2}
```

## Benchmark

```bash
velopt bench caching.negative_cache --quick
```

Lookups in a table, a part of them for names that are not in it. The answers must be equal; time
and the number of `queries` are compared.

## Time complexity

O(1) for a hit of either kind. The number of loads for a missing key is one per `absent_ttl`
instead of one per request.

## Space complexity

At most `max_entries` values and `max_absent` keys.

## Trade-offs

- Something created by another process stays invisible for up to `absent_ttl`. Keep it short, or
  call `forget()` when you hear of the change.
- If almost everything that is asked for exists, there is nothing to gain.
- For a very large, known set of keys a [Bloom filter](https://en.wikipedia.org/wiki/Bloom_filter)
  answers "surely not there" with less memory.

## Limitations

- The loader must raise `Absent` only for the key it was asked for. An `Absent` that comes from a
  lookup of something else inside the loader must be handled there.
- Values are returned as they are, not copied.
- Two callers that miss at the same time both load; see
  [single_flight](../single_flight/README.md).
- `ValueError` for lifetimes that are not above 0 and limits below 1.
- Thread-safe. `load` runs in the calling thread, outside the lock. For coroutines the loader
  would have to be asynchronous, which this class does not offer.

## Tests

`tests/caching/negative_cache` covers both lifetimes and limits, errors that are not absence,
creation right after an absence, writes that happen while a load is running (in both directions),
and many threads.
