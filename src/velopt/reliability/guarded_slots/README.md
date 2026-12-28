# Guarded slots

`reliability.guarded_slots`

## Problem

A request takes a slot, a connection or a temporary file and gives it back on its last line. An
error, a cancellation or a client that stops reading a streamed answer skips that line. Every time,
one slot is lost. Some days later all slots are gone and the service refuses everybody, although it
is idle.

## When to use it

- Work holds something that is limited: slots of a semaphore, pooled connections, temporary files.
- An answer is streamed, so the function that took the slot returns long before the work is over.

## Approach

Put the releases into one object, the lease, and tie that object to the life of the work. For plain
work that is a `with` block. For a stream it is the iterator itself: the lease is handed over to it.

## Baseline implementation

[baseline.py](baseline.py) takes a slot, works, and gives the slot back on the last line; the
streaming version does so after the last item.

## Optimized implementation

[optimized.py](optimized.py):

1. `leased(acquire, release)` acquires and returns a `Lease`. If nothing was acquired, there is
   nothing to release.
2. `Lease.close` takes the release functions out of a queue one by one. Taking one out is a single
   atomic step, so each runs once, no matter how often and from how many threads `close` is called.
   All of them run, even if one fails.
3. `Lease.stream(items)` and `Lease.astream(items)` return an iterator that closes the lease at the
   end of the items, on an error, on a cancellation, on `close()`/`aclose()`, and when it is dropped
   without being used. The last case needs an object: a generator that was never started does not
   run its `finally`.
4. The `with` block closes the lease unless it was handed over. If the block fails after the
   hand-over, the lease is closed all the same.

## Usage

```python
import threading
from velopt.reliability import leased

slots = threading.Semaphore(4)


def answer(lines):
    with leased(slots.acquire, slots.release) as lease:
        lease.add(lambda: print("cleaned up"))
        return lease.stream(line.upper() for line in lines)


print(list(answer(["a", "b"])))
```

With an `asyncio.Semaphore`, write `await slots.acquire()` and directly after it
`with Lease(slots.release) as lease:`. Nothing can be cancelled between the two, because there is no
`await` between them. Run the example with `velopt demo reliability.guarded_slots`.

## Benchmark

```bash
velopt bench reliability.guarded_slots --quick
```

Both variants answer the same requests; some fail and some clients leave early. The answers must be
equal. The figure to look at is `slots_never_given_back`.

## Time complexity

O(r) for r releases, and one extra call for every item of a stream.

## Space complexity

O(r) for each lease.

## Trade-offs

- For work inside one function, `with slots:` or `try`/`finally` is enough. The lease earns its place
  when work outlives the function, or when several things must be given back together.
- The wrapper around a stream adds a call per item. If the items are tiny, group them.

## Limitations

- Releases are plain functions, not coroutines. This is deliberate: a cancelled task could be
  interrupted in the middle of an asynchronous release.
- `NotAcquired` is raised when `acquire` returns `False`. Errors of releases are raised by `close`,
  several as an `ExceptionGroup`. If the `with` block failed itself, its error wins and the failed
  release is added to it as a note.
- `Lease` is safe to close from any thread. Close a stream in the thread that reads it: Python
  refuses to close a generator that is running at that moment, though the lease still ends.
- Release on dropping relies on the garbage collector. CPython does it at once; a reference cycle or
  another implementation can delay it, and so does a stored exception whose traceback still refers to
  the stream. That matters for a reader that fails or is cancelled between two items. To be sure,
  read inside `contextlib.closing(stream)` or `contextlib.aclosing(stream)`.

## Tests

`tests/reliability/guarded_slots` runs random requests that fail, are cancelled or are abandoned and
checks that every counter is back at zero. It covers closing from many threads, failing releases,
late additions, hand-over, streams that never start, and cancellation of asynchronous streams.
