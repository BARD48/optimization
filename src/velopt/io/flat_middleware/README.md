# Flat middleware

`io.flat_middleware`

## Problem

Layers around a web application add headers, count bytes, or write a log line. The convenient way
to write one is `response = await call_next(request)`. For that, the application has to run in a
task beside the layer, and its messages go through a queue, once per layer and request. Streams may
be buffered on the way, and the application no longer notices when sending fails.

## When to use it

- Several layers look at every response, and responses are small or streamed in many pieces.
- The layers observe, or change headers. They do not replace the body.
- You speak ASGI directly, or your framework accepts a plain ASGI application as middleware.

## Approach

A layer needs to see the messages, not to own the response. The server gives the application two
functions, `receive` and `send`. Wrap those, once for all layers, and call the application as
before.

## Baseline implementation

[baseline.py](baseline.py), `wrap_with_tasks`, runs what lies inside each layer in a task of its
own and takes the messages from a queue. It waits for each message to be passed on, so it does not
buffer, and it cancels the task when the request ends early.

## Optimized implementation

[optimized.py](optimized.py), `wrap_responses(app, outer, inner, ...)`:

1. For each request it makes one object per layer from the scope. State lives in its attributes.
2. The wrapped `send` shows each message to the layers, from the innermost out, and passes it to
   the server right away. `start` may return other headers; pieces of the body stay as they are.
3. The wrapped `receive` shows each incoming message to the layers, from the outermost in, also
   the one that says that the client has left.
4. The application runs in the server's own task. Errors and cancellation pass through as the same
   objects, in both directions.
5. `end(error)` is called for every layer, however the request ends.

## Usage

```python
import asyncio

from velopt.io import ResponseLayer, wrap_responses


class CountBytes(ResponseLayer):
    size = 0

    def start(self, status, headers):
        return [*headers, (b"x-counted", b"yes")]

    def body(self, data):
        self.size += len(data)

    def end(self, error):
        print(self.scope["path"], self.size, "bytes", error)


async def application(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"hello"})


async def send(message):  # a server does this
    print(message)


asyncio.run(wrap_responses(application, CountBytes)({"type": "http", "path": "/"}, None, send))
```

| Method of a layer | Called |
|---|---|
| `received(message)` | for each message from the server |
| `start(status, headers)` | before the response starts; returns the headers to send |
| `body(data)` | for each piece of the body, before it is sent |
| `end(error)` | once at the end; `error` is what the application raised, or `None` |

## Benchmark

```bash
velopt bench io.flat_middleware --quick
```

Four layers surround an application that streams its answer, with several requests at a time. All
messages, their headers and what the layers wrote down must be equal. The number of tasks created
for the layers is reported.

## Time complexity

One call per layer and message in both cases. The baseline adds a task per layer and request, and
two switches between tasks per layer and message.

## Space complexity

One small object per layer and request, and nothing for the body. The baseline adds a task and a
queue.

## Trade-offs

- A layer cannot swallow the response or send another one instead. For that, write a plain ASGI
  function around the application.
- If the application works for a long time per message, the layers do not matter and the
  convenient form costs nothing noticeable.
- The methods are not coroutines. A layer that has to wait for something belongs into a plain ASGI
  function too.

## Limitations

- An error in `received`, `start` or `body` is raised inside the application, at its `await`. An
  error in `end` is raised only if the request itself did not fail; else it is a note on that error.
- Only `http` connections are shown to the layers. Other response messages, such as trailers or
  files sent by path, pass unseen; their bytes are not counted.
- If a layer adds a header twice or a wrong length, nobody corrects it.
- Made for one event loop. Each request has its own layer objects, so requests do not share state
  unless you make them.

## Tests

`tests/io/flat_middleware` covers unchanged messages, the order of layers, that no task is made,
streaming without delay, errors in both directions, cancellation, the client leaving, layers that
fail, and equality with the baseline.
