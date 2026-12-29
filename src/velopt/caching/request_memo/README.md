# Once per request

`caching.request_memo`

## Problem

Within one request, several parts need the same thing: the authentication, the audit entry and the
page all load the user. Passing it through every function is tedious, so each part loads it again.
A cache shared by all requests would work too, but it needs an expiry, an invalidation, and care
that nobody sees another user's data.

## When to use it

- The same query or calculation happens more than once while one request, message or job is
  handled.
- Within a request a constant answer is welcome, and the next request should ask again.
- The parts are too far apart to hand the value around.

## Approach

Give each request a memory of its own, tied to its context. It begins empty and is dropped at the
end, so nothing gets old and nothing leaks to others.

## Baseline implementation

[baseline.py](baseline.py): the functions are called each time.

## Optimized implementation

[optimized.py](optimized.py):

1. `request_scope()` puts an empty memory into a `ContextVar`. Tasks and `asyncio.to_thread` copy
   the context, so all parts of a request find the same memory, and other requests do not.
2. `memo` looks up the function and its arguments there. Without a scope it calls the function
   directly.
3. If a coroutine function is asked for the same thing by several tasks at once, one task does the
   work and all wait for it. A caller that is cancelled does not disturb the others; when the last
   one leaves, the work is cancelled.
4. For a plain function used from several threads, the first one computes and the others wait.
5. An exception reaches everybody who waits and is then forgotten.
6. At the end of the scope everything is dropped. A task that outlives its request finds the scope
   closed and calls the functions directly.

## Usage

```python
import asyncio
from velopt.caching import memo, request_scope


@memo
async def load_user(name):
    await asyncio.sleep(0.01)  # a query
    return {"name": name}


async def show_name():
    return (await load_user("ada"))["name"]


async def handle_request():  # in a web application: a middleware
    with request_scope():
        return await asyncio.gather(show_name(), show_name(), show_name())  # one query


assert asyncio.run(handle_request()) == ["ada", "ada", "ada"]
```

Plain functions work the same way with `@memo`.

## Benchmark

```bash
velopt bench caching.request_memo --quick
```

Requests with several parallel parts are served with and without the memory. The pages must be
equal; time and the number of computations (`computed`) are compared.

## Time complexity

O(1) per call for the lookup, plus one computation for each different set of arguments per
request.

## Space complexity

All results of a request stay in memory until it ends. For very long jobs, open a scope per step.

## Trade-offs

- If each function is called once per request, this adds a task or a lock per call and saves
  nothing.
- Nothing is reused between requests. For values that many requests share, use a cache with a
  lifetime, and this one in front of it if needed. If many pages share one structure that is costly
  to explore, such as a menu, use a cheap signature of that structure as the key of a small bounded
  cache.
- A change made during the request is not seen by later calls in it. That is often wanted. If not,
  call the undecorated function, `load_user.__wrapped__`.

## Limitations

- All callers get the same object. Do not change it in place.
- Arguments must be hashable, otherwise the call raises `TypeError`. A method can be marked if its
  object is hashable.
- Generator functions are refused with a `TypeError`.
- A marked function that calls itself with the same arguments waits for itself for ever.
- A coroutine function sees the context variables of the caller that came first.
- Coroutine functions of one scope belong to one event loop. A plain function that waits for
  another thread blocks its own thread.
- Threads started without a copy of the context (`threading.Thread`, most executors) are outside
  of the scope.

## Tests

`tests/caching/request_memo` covers sharing between tasks and threads, separate and nested scopes,
tasks that outlive their request, errors, cancellation of one and of all callers, arguments that
look alike, and proves with a weak reference that results die with the scope.
