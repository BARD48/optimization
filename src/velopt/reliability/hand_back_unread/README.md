# Handing a request back unread

`reliability.hand_back_unread`

## Problem

A replica that is starting, draining or overloaded gets a request that another replica could have
served. It answers with an error, and the client sees it. A balancer that simply tries again is no
better: it cannot know whether the first replica already acted on the request.

## When to use it

- Several equal replicas stand behind a balancer that you control, and it holds the whole body.
- Replicas know for themselves when they are not ready, sooner than a health check does.
- Requests such as orders or payments must not run twice.

## Approach

Let the replica decide before it reads the body, and let it say so in a way that cannot be mistaken
for an ordinary error. The balancer may then send the untouched request to another one. Offer the
body first (`Expect: 100-continue`), so that nothing large travels in vain. Tell the last replica
that there is no other one, so that somebody always answers.

## Baseline implementation

[baseline.py](baseline.py) sends each request to the replica whose turn it is and passes on what it
gets. If the connection breaks, the client gets status 502.

## Optimized implementation

[optimized.py](optimized.py), two halves that work together:

- `HandBackHandler`, a base class for `http.server` handlers. While `is_ready()` is false it answers
  503 with the header `X-Request-Unread: 1` before reading a body, and closes the connection.
- `Balancer`. It sends the headers with `Expect: 100-continue`, looks at the start of the answer,
  and sends the body when it is asked to, or when the replica stays silent for `continue_wait`.

| What happened | Next step |
|---|---|
| connection refused, or lost before any of the body was sent | ask another replica |
| handed back unread | ask another replica |
| lost later, method such as GET, PUT or DELETE | ask another replica |
| lost later, method such as POST | `OutcomeUnknown`, never sent again |
| any other status, also 500 | that is the answer |

The last replica gets the header `X-Last-Choice: 1` and does not refuse. If it cannot be reached,
one that handed the request back is asked again, with that header.

## Usage

```python
import threading
from http.server import ThreadingHTTPServer

from velopt.reliability import Balancer, HandBackHandler


class Orders(HandBackHandler):
    def is_ready(self):
        return self.server.ready

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(201)
        self.send_header("Content-Length", "0")
        self.end_headers()


servers = [ThreadingHTTPServer(("127.0.0.1", 0), Orders) for _ in range(2)]
for server, ready in zip(servers, (False, True)):
    server.ready = ready
    threading.Thread(target=server.serve_forever, args=(0.02,)).start()

balancer = Balancer([server.server_address for server in servers], attempts=2, timeout=10)
answer = balancer.request("POST", "/orders", b'{"item": 1}')
print(answer.status, "after", answer.attempts, "attempts")

for server in servers:
    server.shutdown()
    server.server_close()
```

Run the example with `velopt demo reliability.hand_back_unread`.

## Benchmark

```bash
velopt bench reliability.hand_back_unread --quick
```

Three local servers, one of which is not ready. Each balancer sends the same requests. Every request
must be answered, with the same body as the baseline got wherever it got one. Reported are the
errors that reached the client and the attempts made.

## Time complexity

At most `attempts + 1` exchanges for a request, and never longer than `timeout`.

## Space complexity

The body and the answer are held in memory once.

## Trade-offs

- Offering the body costs one more round trip for each request that has one. Between machines in one
  network that is little; over a long distance it is not.
- With a replica that ignores `Expect`, each body waits for `continue_wait`.
- When all replicas are always ready, there is nothing to gain.
- An exact answer to "may I repeat this" also needs idempotency keys if `OutcomeUnknown` is not
  acceptable. This technique only avoids doubts that can be avoided.

## Limitations

- The two headers are a promise between your own programs. The balancer removes them from what a
  client sends. Do not trust them from servers that are not yours.
- Bodies and answers are held whole: no streaming, no trailers, no upgrade to other protocols.
- One connection for each attempt, plain HTTP. Put your own pool or TLS in `Balancer._ask`.
- `NoReplica`: nobody answered, and it is safe to try later. `OutcomeUnknown`: it may have run.
  Both are `ConnectionError`s.
- `Balancer` may be shared by threads. It blocks: from async code, call it in a thread. A blocked
  call cannot be cancelled, it ends at `timeout`.

## Tests

`tests/reliability/hand_back_unread` runs local servers and raw sockets: refusal before the body is
sent, refused and broken connections at each stage, methods that may and may not repeat, the last
choice, the time limit against a silent and against a dripping server, and header hygiene.
