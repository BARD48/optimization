# Let the client give up an idle connection first

`io.idle_before_peer`

## Problem

A kept connection waits for its next request. The server closes it after some seconds; the client
does not know yet and sends a request on it. The request fails, and for anything that must not
happen twice nobody can tell whether it was carried out. It shows up as a rare, unexplained
"connection reset" or "server disconnected".

## When to use it

- A client, a proxy or a load balancer keeps connections to a server and has pauses.
- Requests that change something travel over them.

## Approach

Of two sides that count the same idle time, the client must stop first, by more than a message
needs to travel. Servers often announce their limit: `Keep-Alive: timeout=5`. Take that, less a
margin, and until then a careful default.

## Baseline implementation

[baseline.py](baseline.py) has a generous limit of its own and sends a request again when it met a
closed connection.

## Optimized implementation

[optimized.py](optimized.py) keeps the rule apart from the connection:

- `IdleLimit` holds the number of seconds. `learn` reads the header of an answer, `allows` says
  whether a connection that was idle for so long may still be used. Put it into any pool.
- `SteadyConnection` is the smallest holder that uses it: one connection, renewed when the limit
  is reached. It never repeats a request.

When the margin would take more than half of the announced time, half is used, so that a server
with a very short limit still sees some reuse.

## Usage

```python
from velopt.io import IdleLimit

limit = IdleLimit(default=4.0, margin=1.0)
print(limit.allows(3.5), limit.allows(4.5))
limit.learn("timeout=75, max=1000")
print(limit.seconds, limit.allows(70), limit.allows(74.5))
```

With a connection:

```python
from velopt.bench.servers import LocalServer, Reply  # stands in for a real server
from velopt.io import SteadyConnection

with LocalServer(lambda request: Reply(b"ok", headers={"Keep-Alive": "timeout=5"})) as server:
    with SteadyConnection(server.host, server.port) as connection:
        print(connection.request("GET", "/"), connection.limit.seconds)
```

## Benchmark

```bash
velopt bench io.idle_before_peer --quick
```

A local server drops connections that were idle for five seconds; the pauses pass on a clock moved
by hand. Both variants must get the same answers. Requests that met a closed connection and
connections opened are reported.

## Time complexity

O(1) per request: one comparison, and one search in a short header.

## Space complexity

O(1).

## Trade-offs

- Connections are renewed a little more often than strictly necessary: those that were idle for
  longer than the client's limit but not yet the server's.
- The rule makes the fault rare, not impossible. A server may close at any time, for example when
  it restarts. Requests that may run twice should still be repeated once.
- If you control both sides, setting the server's limit above the client's does the same.

## Limitations

- Something between client and server (a proxy, a firewall) may have a shorter limit that nobody
  announces. Set `default` for the shortest one you know.
- The margin must be longer than a round trip.
- Only `timeout` is read from the header, in whole seconds; `max` is ignored. HTTP/2 has no such
  header.
- `ValueError` for negative arguments. `SteadyConnection` passes on the errors of `http.client`
  and the socket, closes the connection, and is for one thread at a time. It blocks: in async code
  use only `IdleLimit`.

## Tests

`tests/io/idle_before_peer` covers forms of the header, the limit at its edge, short limits, a
server that hangs up while a fake clock runs, and that a failed request is raised, not repeated.
