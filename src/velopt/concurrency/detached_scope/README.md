# Detached background work

`concurrency.detached_scope`

## Problem

A request answers and starts some work that goes on without it: thumbnails, an index entry, a mail.
The new task copies the context of the request, and with it the request's deadline, its budget and
its trace. The work is cut off when the deadline of a request passes that was answered long ago, and
what it uses is booked on that request.

## When to use it

- Deadlines, budgets, transactions or trace ids travel in `contextvars`.
- Work that is started in a request has to outlive it.

## Approach

Begin the work with an empty context. Pass on only the variables that are named. Give it a time
limit, a bounded number and accounts of its own, all held by an owner with a name.

## Baseline implementation

[baseline.py](baseline.py) creates a task and keeps it in a set, as the documentation of `asyncio`
recommends. The task inherits everything.

## Optimized implementation

[optimized.py](optimized.py):

1. `run_detached(work, owner=..., keep=[...])` takes a function, not a coroutine, and calls it
   inside a new, empty `contextvars.Context`. The present values of the variables in `keep` are put
   in first.
2. The owner allows at most `limit` running pieces and gives each of them `seconds`. One more is
   refused at once and never called.
3. `owner.counts` says how many were started, done, failed, too long, cancelled and refused, and how
   long they ran altogether.
4. `await owner.aclose(finish=10)` takes no new work, lets the running work go on for ten seconds
   and cancels the rest.

## Usage

```python
import asyncio
from contextvars import ContextVar

from velopt.concurrency import DetachedOwner, run_detached

request_id = ContextVar("request_id", default=None)
seconds_left = ContextVar("seconds_left", default=None)


async def write_index_entry():
    await asyncio.sleep(0.01)
    print("indexed for", request_id.get(), "with a deadline of", seconds_left.get())


async def handle_request(owner):
    request_id.set("A7")
    seconds_left.set(0.001)
    run_detached(write_index_entry, owner=owner, keep=[request_id])
    return "saved"


async def main():
    owner = DetachedOwner("index", limit=50, seconds=60)
    print(await asyncio.create_task(handle_request(owner)))
    await owner.aclose(finish=10)
    print(owner.counts)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.detached_scope --quick
```

Simulated requests with a deadline and an account in their context, each of which starts work that
takes longer than the deadline. Compare how much of the background work gets done and how much of
its time is booked on the requests.

## Time complexity

O(variables in `keep`) to start a piece of work.

## Space complexity

O(running work). Contexts are small and share their values.

## Trade-offs

- Everything that travels in the context and is useful, such as a trace id, a tenant or a language,
  is missing too unless it is named. Forgetting one of them is the price of not inheriting all.
- If the work is a part of the request, whose result it waits for, a plain task or a `TaskGroup` is
  right: it should share the deadline.
- Work that must not get lost when the process ends belongs into a stored queue, see
  `reliability.leased_jobs`.

## Limitations

- Only `contextvars` are left behind. What the work reaches through its arguments or a closure, such
  as an open connection of the request, is still shared.
- `keep` passes the value itself. A mutable object is then the same object for both.
- Errors and exceeded limits (`DetachedTooLong`) go to `on_error`, or to the log, and are raised if
  you await the task. `on_error` must not block.
- `DetachedRefused` if the owner is full or closed. `ValueError` for limits that make no sense.
- `aclose` raises `TimeoutError` with the names of work that ignores its cancellation.
- For one event loop; not thread-safe.

## Tests

`tests/concurrency/detached_scope` checks what the work sees of the context, that it goes on
however the request ends, the limits of number and time, the accounts, closing with and without
waiting, a cancelled close and work that ignores its cancellation.
