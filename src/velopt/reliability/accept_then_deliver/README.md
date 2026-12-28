# Accept now, deliver later

`reliability.accept_then_deliver`

## Problem

A caller keeps a connection open while slow work runs. A time-out somewhere in between breaks it,
the caller sends the work again, and the server does it twice without anybody getting the answer.

## When to use it

- Work takes longer than the shortest time-out on the way, and the caller can receive a request.
- Callers repeat requests, and the work is costly.

If the caller waits only a little and may get a fallback, `caching.late_result_kept` is enough. If
the work has effects outside that must happen once, also use `reliability.idempotent_effects`.

## Approach

Answer at once with a call id. Do the work from a durable queue, store the result, then send it,
signed, to the caller's address. A failed delivery is retried on its own, without doing the work
again.

## Baseline implementation

[baseline.py](baseline.py) simulates a held connection with a caller that repeats after a time-out.

## Optimized implementation

[optimized.py](optimized.py), `AcceptDesk`:

1. `accept` stores the call; the same caller and key always give the same id.
2. `work_one` takes a place in the running limit and a call in one statement, runs it and stores
   the result before anything is sent.
3. Deliveries carry `X-Call-Id`, `X-Timestamp` and `X-Signature`, an HMAC over id, time and body.
4. A delivery is tried a bounded number of times with growing pauses, then marked `undelivered`.
   `fetch` still returns the result.

`verify_delivery` is for the receiver: constant-time comparison and an age limit. The receiver
keeps the ids it has seen and drops repeats.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import AcceptDesk, allow_list, verify_delivery

secret = b"a shared secret of 16+ bytes"


def send(url, headers, body, timeout):
    print("received", verify_delivery(secret, headers, body) == headers["X-Call-Id"])
    return 200


with tempfile.TemporaryDirectory() as folder:
    with AcceptDesk(
        Path(folder) / "desk.db",
        secret=secret,
        allowed=allow_list(["https://client.example"]),
        send=send,
    ) as desk:
        ticket = desk.accept("acme", "request-1", [1, 2, 3], "https://client.example/hook")
        desk.work_one(sum)
        print(desk.fetch("acme", ticket.call_id).result)
```

Run the example with `velopt demo reliability.accept_then_deliver`.

## Benchmark

```bash
velopt bench reliability.accept_then_deliver --quick
```

Calls of simulated length against a caller with limited patience; in the second variant each
accept is sent twice. Every answer the holding caller got must arrive in the other variant too.
Look at `answered`, `works_run` and `longest_seconds_held`.

## Time complexity

O(size of payload and result) per call; a claim is an index look-up.

## Space complexity

One row per call on disk. Old rows are not removed.

## Trade-offs

- For work of a second or two, a held connection is simpler and faster; every call here costs
  several synced writes.
- The caller needs an address that can be reached, and has to check signatures. Without it, let it
  poll `fetch`.

## Limitations

- Delivery is at least once: a crash after the receiver accepted sends again.
- `lease` must exceed the longest work; there is no heartbeat.
- The default address check refuses everything. `allow_list` compares scheme, host and port; it
  does not guard against a listed name that resolves to an internal address.
- `ValueError` for a short secret, a refused address or a payload that is not JSON; `KeyMismatch`
  for a reused key; `KeyError` for an unknown call. Authenticating callers is your job.
- Thread-safe; processes of one machine may share the file. The calls block.

## Tests

`tests/reliability/accept_then_deliver` uses an injected clock and sender, and one local server.
It covers repeated keys, the running limit under threads, storing before sending, retries and the
final `undelivered`, lost workers, signatures and addresses.
