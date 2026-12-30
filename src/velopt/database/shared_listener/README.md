# One listener for all subscribers

`database.shared_listener`

## Problem

Parts of a program wait for changes with `LISTEN`. A listening connection can do nothing else, so
each part holds one, in every process: twenty subscribers in ten processes take two hundred server
processes that sleep. And when such a connection breaks, its subscriber waits for ever.

## When to use it

- Several subscribers of one process wait for changes in PostgreSQL.
- They read the data themselves after a signal; the signal only says when.

## Approach

One connection per process listens. It passes each signal to the subscribers of its topic by setting
a flag, so ten signals before a subscriber looks are one wake-up. After a new connection everybody
looks once, because a signal may have been lost. A slow poll is the safety net for everything else.

## Baseline implementation

[baseline.py](baseline.py) gives each subscriber a connection that listens.

## Optimized implementation

[optimized.py](optimized.py):

1. `signal(topic)` builds the `pg_notify` that a writer sends inside its transaction. The server
   delivers it with the commit, so a subscriber that looks then sees the change.
2. All topics use one channel and travel in the text of the notification. A new subscriber needs no
   statement.
3. `NotificationHub` runs one task. It listens, sets flags, asks for a sign of life when it is
   quiet, and replaces the connection after pauses that grow.
4. `Subscription.wait` returns `start`, `signal`, `reconnect` or `poll`. In every case the
   subscriber does the same: look.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import asyncio
import os

import psycopg

from velopt.database import NotificationHub, signal

DSN = os.environ["VELOPT_TEST_DSN"]


def connect():
    return psycopg.AsyncConnection.connect(DSN, connect_timeout=10)


async def main():
    async with NotificationHub(connect) as hub, hub.subscribe("jobs") as subscription:
        print(await subscription.wait())  # 'start': look at the data for the first time
        while not hub.listening:
            await asyncio.sleep(0.01)
        print(await subscription.wait())  # 'reconnect': the hub listens from now on
        async with await connect() as writer:
            # ... the writes themselves, then in the same transaction:
            await writer.execute(*signal("jobs"))
        print(await subscription.wait())  # 'signal'


# The selector loop is what psycopg needs on Windows; elsewhere asyncio.run(main()) is enough.
with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
    runner.run(main())
```

A subscriber is usually a loop: `async for reason in subscription: await look()`.

## Benchmark

```bash
velopt bench database.shared_listener --quick
```

A counter is raised by a burst of commits, each with a signal, and every subscriber follows it to
the last value. `connections` counts the listening connections, `wake_ups` how often subscribers
were woken. It needs a server and is skipped without one.

## Time complexity

O(subscribers of the topic) for a signal, without waiting for any of them.

## Space complexity

One connection per process, and one flag per subscriber however many signals come.

## Trade-offs

- With one subscriber there is nothing to share, but the reconnect and the poll are still worth it.
- Every process hears the signals of all topics. With very many topics or signals per second, that
  is work for nothing; use several channels then. PostgreSQL also commits transactions that notify
  one at a time.
- If every single event matters, not only the latest state, store the events in a table and use the
  signal to say that there are new ones.

## Limitations

- A signal says "look", never "this is the new value". Signals can be merged and can come once too
  often; read the data after `wait` returns.
- `LISTEN` needs a direct connection. Behind a pooler in transaction mode nothing is heard, and only
  the poll is left. Sending through the pooler works.
- While the connection is away, changes are seen at the pace of `poll_seconds`, or with the
  reconnect.
- Errors of `connect` and of the connection are kept in `last_error` and never reach a subscriber.
  `wait` raises `HubClosed` once the hub is closed, and `async for` ends.
- For one event loop, and not for several threads. A topic has at most 7,999 bytes.

## Tests

`tests/database/shared_listener` checks that a signal comes with the commit and never after a
rollback, that a burst is one wake-up, that twenty subscribers use one connection, that a subscriber
that does not look delays nobody, that a cut connection is replaced and everybody looks again, that
polling goes on without a server, and that closing leaves no connection and no task.
