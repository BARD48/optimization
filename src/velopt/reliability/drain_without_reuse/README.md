# Drain without reuse

`reliability.drain_without_reuse`

## Problem

One of several servers is stopped for an update. Clients keep connections open and send the next
request on one that the server is just closing. They get an error and cannot know whether the
request was run. If they repeat it, an order is placed twice; if they do not, it may be lost.

## When to use it

- Servers are stopped or replaced while requests keep coming.
- Clients or proxies keep connections open (HTTP keep-alive), and not every request may be repeated.

## Approach

Make sure that what fails is the connect and never a request. A connect that is refused has sent
nothing, so another server can be asked without any doubt. For this, the server announces its end in
each answer, clients stop using it, and only then does it close anything.

## Baseline implementation

[baseline.py](baseline.py) has a server that closes everything at once and a client that repeats
whatever fails.

## Optimized implementation

[optimized.py](optimized.py). The server, in the order of `drain(announce, linger, limit)`:

1. Every answer now carries `Connection: close`. New connections are still taken for `announce`
   seconds.
2. Those already connected are accepted, and the listener closes. New connects are refused.
3. A connection without a request stays open until it was idle for `linger` seconds, counted from
   its last answer. If a request comes on it, it is answered.
4. Requests that are being worked on are finished. After `limit` seconds they are cut and counted in
   the report.

`ReplicaClient` keeps to its side:

1. It does not use a connection that was idle for `max_idle` seconds, which has to be clearly
   shorter than `linger`, or that is closed.
2. After `Connection: close` or a failed connect, it prefers other servers for a while.
3. If a connect fails, it goes on to the next server. A request that was sent is never sent again:
   `SentButUnanswered` leaves this decision to you.

## Usage

```python
import logging

from velopt.reliability import DrainingHandler, DrainingServer, ReplicaClient


class Hello(DrainingHandler):
    def do_GET(self):
        body = b"hello"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        logging.getLogger("hello").debug(format, *args)


servers = [DrainingServer(("127.0.0.1", 0), Hello).start() for _ in range(2)]
client = ReplicaClient(
    [server.server_address for server in servers], max_idle=0.1, connect_timeout=0.5
)

print(client.request("GET", "/").body)
report = servers[0].drain(announce=0.1, linger=0.3, limit=10)
print("cut:", report.cut)
print(client.request("GET", "/").body)

client.close()
servers[1].drain(announce=0, linger=0, limit=10)
```

In a service, call `drain()` from the main thread after the signal to stop has arrived.

## Benchmark

```bash
velopt bench reliability.drain_without_reuse --quick
```

Clients send orders without a pause to two local servers, of which one is stopped half way. Compare
the orders that ran twice. The time of the drain is waiting that is intended.

## Time complexity

The thread of an idle connection looks up four times in a second whether it was given up, because a
blocked read does not notice that on every system. A drain takes at least `announce`, at most
`limit` seconds, and usually `linger`. While it waits, it looks at all open connections when one of
them ends or is due.

## Space complexity

One thread and one entry for each open connection.

## Trade-offs

- Stopping takes seconds. The platform must wait that long before it ends the process.
- During the drain every request on the stopping server costs its client a new connection.
- If all requests may be repeated, repeating them is simpler.
- The threads and `http.server` of the standard library are for modest loads. In a larger server
  apply the same order of steps with its own hooks.

## Limitations

- Behind a proxy or a load balancer, the proxy is the client. Its time for idle connections must be
  shorter than `linger`, and it has to stop choosing the server, for example by a health check that
  shows `draining`.
- A client that ignores the rules can still lose a request, but the server never closes a connection
  on which it has begun to work before `limit`.
- Between the last accept and the close of the listener there is an instant in which a new
  connection is reset. The client then raises `SentButUnanswered`. A longer `announce` makes this
  unlikely, because by then clients avoid the server.
- A server that crashes says no goodbye. For repeats after that, use
  `reliability.idempotent_effects`.
- Do not call `drain()` from a handler: it would wait for itself.
- A client that stops in the middle of a request loses its connection after `timeout` seconds, an
  attribute of the handler.
- A refused connect can take a while on some systems; `connect_timeout` limits it.
- Server and client are thread-safe.

## Tests

`tests/reliability/drain_without_reuse` stops one of two servers while eight clients send requests,
and counts how often each ran. It also covers requests in flight, the limit, idle connections,
connections not yet accepted, halves of requests, refused connects, requests without an answer, and
that the thread of a closed connection ends.
