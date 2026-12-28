# Skip requests whose client has left

`io.peer_gone`

## Problem

Under load, requests wait in a queue. Clients run into their timeout, close the connection and try
again. The server still works through the abandoned requests, one after the other, and so the new
ones wait too long as well.

## When to use it

- Requests wait before a worker takes them, and the work is far dearer than a system call.
- Clients have timeouts, or people who press "reload".

## Approach

At its turn, before the work starts, look at the socket: is there an end or an error to read? The
look neither waits nor consumes data. If the answer is not clear, serve the request.

## Baseline implementation

[baseline.py](baseline.py) works on every request in the queue. Only sending the answer would show
that nobody waits for it.

## Optimized implementation

[optimized.py](optimized.py):

1. `poll` with no waiting time, or `select` where there is no `poll` as on Windows, tells whether a
   read would return at once. If not, the client is there and quiet: the usual case.
2. Otherwise `recv` with `MSG_PEEK` looks at one byte and leaves it in place. No byte means that
   the client has closed; a connection error means that it has reset the connection.
3. Data means that the client is, or was, there. Any other error is no proof either. Both are
   served.
4. `answer_waiting` does this for a queue, for each request when its turn comes and not earlier.

## Usage

```python
import socket

from velopt.io import peer_closed

client, server = socket.socketpair()
print(peer_closed(server))
client.sendall(b"next request")
print(peer_closed(server), server.recv(100))
client.close()
print(peer_closed(server))
server.close()
```

In a handler of `http.server`, ask `peer_closed(self.connection)` before the work. In long work,
ask again between its steps.

With `asyncio` the event loop reads the socket itself: use `writer.is_closing()` and
`reader.at_eof()` there. ASGI servers report it as an `http.disconnect` message.

## Benchmark

```bash
velopt bench io.peer_gone --quick
```

Half of the clients in a queue have closed their end. The answers for those still there are
compared, and the requests worked on are counted.

## Time complexity

O(1), at most three system calls per request, instead of the whole work for a client that has left.

## Space complexity

O(1).

## Trade-offs

- For work that takes microseconds the look costs more than it saves.
- A client that closed only its sending half and waits for the answer is taken for one that left.
  Few HTTP clients do this; if yours do, do not use it.
- Work with an effect, such as an order, is perhaps better finished even if nobody listens.

## Limitations

- While unread data waits, for example a second request or a body not yet read, the end behind it
  is not visible: the request is served.
- A TLS client that says goodbye properly leaves such data, so mostly those that just close are
  noticed.
- Behind a proxy you see the proxy. It must close its connection when the client leaves.
- A client that vanished without a word, by a cut cable, is noticed only by keep-alive probes.
- For stream sockets only: an empty datagram looks like an end.
- Never blocks and changes nothing, but nobody else may read or close the socket at that moment.

## Tests

`tests/io/peer_gone` covers quiet, closed, half-closed and reset connections, sockets with and
without a timeout, data that must stay, a TLS socket, a socket that is not connected, and a client
that leaves while the one before it is served.
