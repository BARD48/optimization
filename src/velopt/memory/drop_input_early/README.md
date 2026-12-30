# Drop the input early

`memory.drop_input_early`

## Problem

A request handler reads a large payload, extracts a little from it and then waits for a slow
service. During the wait a local variable, a caller's variable or an attribute of the request still
refers to the payload. With hundreds of requests waiting, that is hundreds of payloads nobody needs.

## When to use it

- Large inputs, a small result, and then a long wait: calls to other services, queues, locks.
- Many of these waits happen at the same time.

## Approach

Do not pass the payload itself around. Pass a holder it can be taken out of, once. Whoever uses the
value empties the holder, and so every caller that refers to the holder lets go of it too.

## Baseline implementation

[baseline.py](baseline.py) is a holder that keeps its value, like a request object with an attribute.

## Optimized implementation

[optimized.py](optimized.py), `Handoff`:

1. `take()` removes the value from the holder and returns it.
2. Used as an argument, `extract(payload.take())`, the value has no name in the waiting function and
   dies when `extract` returns.
3. A second `take()` raises `AlreadyTaken`, or loads the value again if `reload` was given. That
   serves retries: reading a payload again is rare, keeping it for the case is not.

## Usage

```python
import asyncio
from velopt.memory import Handoff


async def handle(payload: Handoff) -> int:
    words = len(payload.take().split())  # the text is freed on this line
    await asyncio.sleep(0)  # the slow service
    return words


print(asyncio.run(handle(Handoff("a large text " * 1000))))
```

With a loader: `Handoff(data, reload=lambda: path.read_bytes())`, or `Handoff(reload=...)` alone.

Run the example with `velopt demo memory.drop_input_early`.

## Benchmark

```bash
velopt bench memory.drop_input_early --quick
```

Requests arrive one after the other, checksum their payload and wait until all have arrived.
`payloads_alive_during_wait` counts, through weak references, the payloads in memory at that moment.

## Time complexity

O(1) for each `take`.

## Space complexity

Large inputs exist while they are being worked on, not while their requests wait.

## Trade-offs

- If the wait is short or few requests wait at once, there is nothing to gain.
- With `reload`, a retry costs a second read. If retries are common, keep the small extract for the
  retry and not the payload.
- `del payload` in the function helps only when no caller holds the value. The holder covers those.

## Limitations

- **Do not give the value a name** in the function that waits: `data = payload.take()` keeps it alive
  as a local variable does.
- A caught exception keeps the frames of its traceback, and with them their variables. Wait for a
  retry after the `except` block has ended, not inside it.
- Whatever `extract` returns must not refer to the input: a `memoryview` slice or an object that
  stores the input keeps all of it.
- `AlreadyTaken` is a `RuntimeError`. Errors of the loader pass through.
- `take` is safe between threads: one caller gets the value. The loader may run several times.
- CPython frees the value at once. Interpreters without reference counting free it at their next
  collection.

## Tests

`tests/memory/drop_input_early` proves with weak references that the input is gone before the wait
begins, also through several callers and after a failure, and covers retries and threads.
