# Negotiate the compact form

`io.negotiate_compact`

## Problem

A producer sends numbers as decimal text, or a picture in full size, and the consumer turns them
into 32 bit floats or a thumbnail. The producer could have sent exactly that. Both sides do work
that the other one undoes, and a multiple of the needed bytes travels between them.

## When to use it

- The producer can send a compact encoding or the final size on request, now or after an update.
- Consumers and producers are updated at different times, so either form may come.
- The value is large, or fetched often.

## Approach

Name the compact form in the request and allow the plain one as well. Then look at what the answer
says it is, and at its length. Decode the compact form if it came; convert the plain one if not.

## Baseline implementation

[baseline.py](baseline.py), `fetch_plain`, takes the default answer and converts it.

## Optimized implementation

[optimized.py](optimized.py), `fetch_compact`:

1. Sends an `Accept` header with the compact type first and the plain type after it.
2. An answer counts as compact only if it declares that type with the parameters that were asked
   for, and if its length is the declared and the expected one.
3. An answer of the plain type is converted. The wish cost nothing.
4. An answer that claims to be compact and is not, or that refuses the wish (status 406 or 415), is
   thrown away, and the plain form is asked for once.
5. The result says which way it went and how many bytes came, so that you see whether a producer
   honours the wish.

## Usage

```python
import json
from array import array

from velopt.bench.servers import LocalServer, Reply, ask  # stand in for a server and a client
from velopt.io import AnswerForm, fetch_compact

numbers = [0.25, -1.5, 3.0]


def producer(request):
    if "application/x-float32" in request.headers["Accept"]:
        body = array("f", numbers).tobytes()
        return Reply(body, headers={"Content-Type": "application/x-float32"})
    return Reply(json.dumps(numbers).encode(), headers={"Content-Type": "application/json"})


compact = AnswerForm("application/x-float32", lambda body: array("f", body), size=3 * 4)
plain = AnswerForm("application/json", lambda body: array("f", json.loads(body)))

with LocalServer(producer) as server:
    print(fetch_compact(lambda a: ask(server.url(), headers={"Accept": a}), compact, plain))
```

| Argument | Meaning |
|---|---|
| `send` | `send(accept)` makes one request; returns `status`, `headers` and `body` |
| `compact`, `plain` | an `AnswerForm`: media type, a function that decodes, and the exact size if known |

Wishes that belong into the address or the body of the request, such as a width in pixels, are added
by your `send`. Set `size`, or a parameter in the type, so that a producer that ignores them is
noticed.

## Benchmark

```bash
velopt bench io.negotiate_compact --quick
```

A local server has vectors of which a quarter of the dimensions is needed. One variant takes the
decimal text, one gets the compact form, and one asks a server that does not know it. The resulting
floats must be equal to the last bit; the bytes received are reported.

## Time complexity

One request in the normal cases, two after a wrong answer. Decoding the compact form is a copy;
the plain form is parsed and converted, O(size of the text).

## Space complexity

The body and the value. The baseline also holds the parsed plain value, often many times larger.

## Trade-offs

- For small values the difference is lost in the cost of the request.
- Both forms have to be written, tested and kept equal, and the producer has to offer the second.
- A producer that always gives wrong compact answers costs two requests each time. Look at
  `requests` and stop asking it.
- Compressing the transfer is simpler and helps with text, but both sides still convert.

## Limitations

- The check covers type and length, not content. Bytes in the wrong order or of another precision
  look right if the type does not say so: put such facts into the media type.
- If shared caches lie between the two, the producer must send `Vary: Accept`.
- Rounding must happen the same way on both sides. Decimal text of 64 bit floats, rounded once to
  32 bits, gives the same value; text that was shortened before does not.
- `WrongAnswer` (a `ValueError`) if no usable answer came; errors of `send` and of the plain form's
  `decode` are passed on. Bodies are held in memory; a limit on their size is up to `send`.
- No state, so safe for threads. The call blocks: in async code run it in a thread.

## Tests

`tests/io/negotiate_compact` covers honoured, ignored and refused wishes, wrong types, parameters
and lengths, bodies that cannot be decoded, answers that never fit, floats at the edges of their
range, and a real local server.
