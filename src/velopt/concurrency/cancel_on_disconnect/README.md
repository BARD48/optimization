# Cancel on disconnect

`concurrency.cancel_on_disconnect`

## Problem

A browser tab is closed, a caller runs out of time. The handler does not notice: it goes on
querying, computing and calling other services, and finds out when it wants to send the answer.
Under load many clients give up, so a growing part of the work is done for nobody.

## When to use it

- Answers take long, or keep something scarce busy: a slot, a connection, a paid service.
- The server speaks ASGI, or hands over messages in the same way: `await receive()` returns a
  dictionary with a `type`.
- The work reacts to cancellation, as `asyncio` code does at every `await`.

## Approach

Once the request body has been read, the next message can only be the disconnect. So nobody has to
ask: one task waits for that message while the work runs, and whichever ends first decides.

## Baseline implementation

[baseline.py](baseline.py) has two usual ways: `run_to_the_end`, which never looks, and
`run_and_ask`, which looks once a second.

## Optimized implementation

[optimized.py](optimized.py):

1. `ClientChannel` wraps `receive` and allows one reader at a time. Two readers would steal each
   other's messages.
2. `run_while_connected` starts the work and `client.gone()` side by side.
3. If the work is first, the waiting task is ended and the result returned as it is.
4. If the client is first, the work is cancelled once and awaited, and `ClientGone` is raised.
5. A message that is not a disconnect is kept for the next reader. After `most_kept` of them
   the channel is no longer read, so that a client cannot fill the memory with a body nobody reads.

## Usage

```python
import asyncio

from velopt.concurrency import ClientChannel, ClientGone, run_while_connected


async def app(scope, receive, send):
    client = ClientChannel(receive)
    body, more = b"", True
    while more:
        message = await client()
        body += message.get("body", b"")
        more = message.get("more_body", False)

    async def work():
        await asyncio.sleep(0.01)  # queries, calls, computations
        return body.upper()

    try:
        answer = await run_while_connected(client, work)
    except ClientGone:
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": answer})


async def try_it():
    messages = asyncio.Queue()
    messages.put_nowait({"type": "http.request", "body": b"hello"})

    async def send(message):
        print(message)

    await app({"type": "http"}, messages.get, send)


asyncio.run(try_it())
```

For work with effects, such as a payment, pass `must_finish=True`: it runs to its end, only the
answer is dropped.

## Benchmark

```bash
velopt bench concurrency.cancel_on_disconnect --quick
```

Simulated requests, a third of which are given up at a random moment. All variants give the same
answers to the clients that stayed. `wasted_steps` counts steps that began after their client had
left.

## Time complexity

O(1) for each request: one more task. Nothing is asked repeatedly.

## Space complexity

O(1) for each request, plus at most `most_kept` unexpected messages.

## Trade-offs

- For answers that take a few milliseconds the second task costs more than it can save.
- A cancelled computation may have been nearly done. If its result could go into a cache for the
  next caller, let it finish.
- Work that was handed to a thread or another service goes on there. Only what the coroutine would
  have started afterwards is saved.

## Limitations

- Read the whole request body before. While the work runs, any other read of the same channel
  raises `RuntimeError`.
- Some servers or proxies notice late that a client is gone, or not at all. Then the work runs to
  its end as before.
- Work that ignores its cancellation is waited for.
- If the work fails while it is being cancelled, its error is the cause (`__cause__`) of
  `ClientGone`. With `must_finish` the error itself is raised.
- An error of `receive` ends the work like a departure and is then raised.
- If the caller is cancelled, the work is cancelled and awaited, also with `must_finish`.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/cancel_on_disconnect` covers clients that stay and leave at every moment, work
that must finish, failing work and cleanups, unexpected messages, a second reader, a failing
channel, cancellation of the caller, and that no task is left.
