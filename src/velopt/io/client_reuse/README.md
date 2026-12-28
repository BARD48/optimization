# Reuse HTTP connections

`io.client_reuse`

## Problem

Every request opens a connection of its own. That costs a round trip, one or two more with TLS,
and a handshake on both sides, before the first byte of the request travels. The connection is
then thrown away.

## When to use it

- A program sends many requests to a few servers.
- The servers are not on the same machine, or use TLS.
- You want no dependency for it. If you already use an HTTP library with sessions, keep one
  session for the whole program instead: it holds such a pool.

## Approach

Keep a connection after the answer has been read to its end, and hand it to the next request for
the same scheme, host, port and identity. Limit how many there are and how long one may wait.

## Baseline implementation

[baseline.py](baseline.py) connects, asks, reads and closes. One-line helpers do the same.

## Optimized implementation

[optimized.py](optimized.py), `ConnectionPool`:

1. Takes the idle connection that was used last; closes those that waited longer than
   `idle_limit`.
2. Opens a new one when there is none and fewer than `per_server` exist; otherwise waits for one,
   at most `timeout` seconds.
3. Gives a connection back only when the whole answer was read and the server did not ask to close.
4. A server may close a waiting connection at the moment a request leaves. If a **kept** connection
   fails before an answer arrives and the method is **idempotent**, the request is sent once more
   on a new connection. A `POST` is not, because the server may have acted on it.
5. The identity is part of the key. Without `identity=` it is a digest of the `Authorization`,
   `Proxy-Authorization` and `Cookie` headers, so different users never share a connection. The
   pool stores no cookies.

## Usage

```python
from velopt.bench.servers import LocalServer  # stands in for a real server
from velopt.io import ConnectionPool

with LocalServer(lambda request: b"hello") as server, ConnectionPool(per_server=4) as pool:
    for _ in range(3):
        answer = pool.request("GET", server.url("/greeting"))
    print(answer.status, answer.body, "connections:", server.connections)
```

| Argument | Meaning |
|---|---|
| `per_server` | most connections per scheme, host, port and identity |
| `idle_limit` | seconds after which a waiting connection is not used again |
| `timeout` | seconds for the connect, for each read, and for a free connection |
| `tls` | an `ssl.SSLContext`; by default the one `http.client` makes |

## Benchmark

```bash
velopt bench io.client_reuse --quick
```

The same addresses are fetched from a local server both ways. The bodies must be equal; the
number of connections the server accepted is reported.

## Time complexity

One connection set-up per server instead of one per request. Taking and returning a connection
costs O(number of servers with idle connections), to close the expired ones.

## Space complexity

At most `per_server` sockets per key, and an answer held whole.

## Trade-offs

- For a single request there is nothing to reuse.
- On the same machine and without TLS a new connection is cheap, so the gain is smallest there.
- Idle connections occupy the server too. Keep `per_server` and `idle_limit` low when many clients
  share it.
- A connection stays with the machine it reached. After a change in DNS it moves only when it
  expires.

## Limitations

- Keep `idle_limit` below the server's own limit; otherwise a `POST` can fail on a connection that
  was just closed. See `io.idle_before_peer`.
- Answers are read whole and are not limited in size. No redirects, proxies, cookies or
  decompression.
- `PoolTimeout` when no connection becomes free, `RuntimeError` after `close()`, `ValueError` for
  a wrong address; errors of `http.client` and the socket are passed on and end that connection.
- `timeout` bounds each read, not the whole answer.
- Safe for threads. In async code call it in a thread.
- Do not take a pool across `fork`: two processes would talk on one connection.

## Tests

`tests/io/client_reuse` uses a counting server and covers reuse, the limit per server, expiry with
a fake clock, one retry only, no retry for `POST` or after a part of the answer, separation of
identities, errors, and that closing the pool closes every connection.
