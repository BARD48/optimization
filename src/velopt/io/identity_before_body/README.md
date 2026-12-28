# Identity before body

`io.identity_before_body`

## Problem

The whole body of a request is read into memory, and only then is it checked who sent it. Somebody
without a key, or with a huge upload, costs as much as a good caller before being refused.

## When to use it

- Requests can be large, and the key, session or tenant is in the headers.
- You speak ASGI directly, or your framework takes a plain ASGI application as middleware.

For refusing a request in order to send it elsewhere use `reliability.hand_back_unread`; to limit
files you download yourself, `io.bounded_download`.

## Approach

Decide identity and declared size from the head. Read the body afterwards and count it, because
the declared size proves nothing. After a refusal, drain a small rest or close the connection.

## Baseline implementation

[baseline.py](baseline.py), `read_then_check`.

## Optimized implementation

[optimized.py](optimized.py), `head_gate`: two different `Content-Length` values, or a length
together with chunked encoding, are refused without reading. A caller that sent
`Expect: 100-continue` is answered without being asked for the body.

## Usage

```python
import asyncio

from velopt.io import head_gate


async def app(scope, receive, send):
    await send({"type": "http.response.start", "status": 201, "headers": []})


async def main():
    gated = head_gate(app, identify=lambda headers: 401, max_body=1_000_000)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            print(message["status"])

    await gated({"type": "http", "headers": []}, receive, send)


asyncio.run(main())
```

Run the example with `velopt demo io.identity_before_body`.

## Benchmark

```bash
velopt bench io.identity_before_body --quick
```

Uploads of which half have a wrong key, fed by an in-process caller. Both variants answer the same
statuses. Look at `refused_body_bytes_read`.

## Time complexity

O(headers) for a refusal, plus at most `drain` bytes.

## Space complexity

O(headers); the body is not kept by the gate.

## Trade-offs

- For small bodies nothing is gained.
- A refusal that closes the connection makes a well-behaved caller open a new one, and a caller
  still sending may see a reset before the answer.

## Limitations

- What a server or proxy in front has buffered already is not saved.
- How a connection is closed is the server's business; the gate only asks for it in the answer.
- `ValueError` for negative limits. Exceptions of `identify` are passed on. An application that
  catches every exception around `receive` also catches `BodyRejected`.
- One event loop; requests share nothing.

## Tests

`tests/io/identity_before_body` drives the gate with scripted messages: no read on refusal, the
drain bound and its time limit, contradicting headers, chunked and lying bodies.
