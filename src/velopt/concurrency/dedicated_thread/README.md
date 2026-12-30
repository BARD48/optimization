# One owner thread for a library that is not thread-safe

`concurrency.dedicated_thread`

## Problem

Some libraries may be called by one thread at a time, some only by the thread that opened the
object: many C libraries, GUI toolkits, an SQLite connection with its default settings. A lock
around every call covers the first kind only. Both kinds share a second trap. A caller asks for an
object, is cancelled while the library is still opening it, and nobody closes what comes out.

## When to use it

- A library is not thread-safe, or ties its objects to one thread.
- It is used from several threads, from an event loop, or from both.
- Objects must be closed whatever happens to the caller.

## Approach

One thread owns the library. Everybody else sends calls to it, and gets back the result or the
error. Because there is one thread and one queue, calls cannot overlap, their order is known, and
"close it" can simply be queued behind "open it", whether or not the opening has finished.

## Baseline implementation

[baseline.py](baseline.py) holds a lock during each call. Async callers go through
`asyncio.to_thread`, so the library sees many threads.

## Optimized implementation

[optimized.py](optimized.py) uses a `ThreadPoolExecutor` with exactly one thread:

1. `call` waits for the result, `call_async` awaits it, `submit` returns a future. A call made in
   the owner thread itself runs at once, so calls may be nested.
2. `opened` and `opened_async` open an object, remember it in the owner thread, and queue its close
   when the block ends. A caller that is cancelled during the opening leaves at once; the close is
   already queued behind the open.
3. `stop` refuses new calls, lets the queued ones finish, closes what is still open, last opened
   first, and ends the thread.

## Usage

```python
import sqlite3
from velopt.concurrency import OwnerThread

with OwnerThread() as owner:
    with owner.opened(lambda: sqlite3.connect(":memory:"), sqlite3.Connection.close) as db:
        owner.call(db.execute, "CREATE TABLE notes (text TEXT)")
        owner.call(db.execute, "INSERT INTO notes VALUES ('hello')")
        rows = owner.call(lambda: db.execute("SELECT text FROM notes").fetchall())
print(rows)
```

In a coroutine use `await owner.call_async(...)` and `async with owner.opened_async(...)`. Run the
example with `velopt demo concurrency.dedicated_thread`.

## Benchmark

```bash
velopt bench concurrency.dedicated_thread --quick
```

Eight threads insert rows through one SQLite connection. The table's content is compared.
`threads_seen` is the number of threads the library was called from. The time shows what the extra
hand-over costs.

## Time complexity

O(1) for each call, plus a switch to the owner thread and back.

## Space complexity

O(calls that wait + objects that are open), and one thread.

## Trade-offs

- **It is slower than a lock for short calls**, because each call changes threads twice. Put several
  steps into one function and send that. If the library accepts any thread and only forbids calls
  at the same time, and every caller is a plain thread, the lock is the better choice.
- All calls share one thread, so one slow call delays all others. For more throughput run several
  owners, each with its own object, if the library allows that.

## Limitations

- Results must be plain data, or be used only through further calls. An object that leaves the
  thread and is used directly breaks the rule again, as does a cursor that is read elsewhere.
- A call that runs cannot be interrupted. A caller that is cancelled gets no result; a call that has
  not begun is withdrawn.
- The queue has no limit. `call` slows its own caller down; many `submit` calls do not.
- After `stop`, calls raise `RuntimeError`. If a close fails and nobody waits for it, `stop` raises
  its error.
- `call` and `stop` block: not for use on an event loop. `stop` cannot be called from the owner
  thread.

## Tests

`tests/concurrency/dedicated_thread` lets threads and tasks call a library that detects overlaps and
notes its threads, and checks order, nested calls, errors, a caller cancelled before, during and
after opening and twice while closing, failing closes, and that `stop` leaves nothing open.
