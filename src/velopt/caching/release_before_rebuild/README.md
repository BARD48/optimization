# Release the old snapshot before building the new one

`caching.release_before_rebuild`

## Problem

A process keeps a large object in memory, an index or a table, and rebuilds it from time to time.
Usually the new one is built first and then swapped in. For the length of the build both exist, so
the process needs twice the memory, although the old one has expired and may not be used any more.

## When to use it

- The object is a large part of the memory the process may use.
- After its expiry the old object must not be served, so callers have to wait for the new one
  anyway.
- The object can be built again from its source at any time.

## Approach

Let go of the expired object first, then build. Take care that nothing else keeps it alive, not
even a local variable of a thread that waits for the new one.

## Baseline implementation

[baseline.py](baseline.py) builds the new object and then replaces the old one, under one lock for
all keys.

## Optimized implementation

[optimized.py](optimized.py):

1. A reader that finds a valid object takes it without a lock.
2. Otherwise it forgets the reference it just read, takes the lock of this key, and looks again:
   another thread may have finished the build.
3. The thread that builds removes the object from its slot, and only then calls `build`. In
   CPython an object is freed as soon as nothing refers to it, so its memory can be used by the
   build.
4. Each key has a lock of its own: building one key does not block another.
5. If the build fails, the slot is empty and the next caller tries again. An expired object is
   never served as a fallback.

## Usage

```python
from velopt.caching import ExclusiveSnapshot


def build_index(name):
    return {number: f"{name} {number}" for number in range(1000)}


indexes = ExclusiveSnapshot(build_index, max_age=600)
assert indexes.get("products")[7] == "products 7"
assert indexes.get("products") is indexes.get("products")
indexes.drop("products")  # the source has changed: the next get builds again
indexes.drop_expired()  # call it now and then if some keys are no longer asked for
```

## Benchmark

```bash
velopt bench caching.release_before_rebuild --quick
```

An index is built and rebuilt several times. The contents must be equal; what is compared is the
peak of Python's allocations and how many indexes were alive at once (`most_alive_at_once`).

## Time complexity

The same as the baseline: one build per key and lifetime. A read of a valid object is O(1).

## Space complexity

One object per key plus what the build itself needs; the baseline needs two objects of the key
that is rebuilt.

## Trade-offs

- During the build there is nothing to serve, so callers of this key wait. If a slightly old
  object is acceptable and memory is not short,
  [stale_while_refresh](../stale_while_refresh/README.md) spares them the wait.
- If the build fails, there is no old object to fall back to. That is the price of the free
  memory.
- For small objects the peak does not matter and swapping is simpler.

## Limitations

- A reader that still works with the old object keeps it alive. That is safe, but then two exist.
  Do not store the returned object; ask for it each time.
- An object in a reference cycle is not freed when the last reference goes. Call `gc.collect()` at
  the start of `build` if yours has cycles.
- Freed memory can be used again by the process, but the allocator may not return it to the
  system.
- Expired objects of keys nobody asks for stay until `drop_expired()` is called. The slot of a
  key, a lock and an empty reference, stays for good: use it for a limited set of keys.
- `build` runs in the calling thread; from a coroutine use `asyncio.to_thread`. A `build` that
  asks for its own key waits for itself for ever.
- `ValueError` if `max_age` is not above 0. Exceptions of `build` reach the caller.

## Tests

`tests/caching/release_before_rebuild` proves with weak references that the old object is gone
when `build` starts, also while other threads wait, and covers readers that keep theirs, failing
builds, keys that are built side by side, one build for many threads, and `drop` during a build.
