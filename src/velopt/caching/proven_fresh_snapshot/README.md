# Proven fresh snapshot

`caching.proven_fresh_snapshot`

## Problem

Settings, permissions or a routing table are read on every request, only to make sure that nothing
has changed. Trusting them for a fixed time saves the reads, but then every change is seen late.
Waiting for a pushed notice is quick, but a dead connection and a quiet one look the same.

## When to use it

- The value is read far more often than it changes.
- The source can push a notice when it changes, through a channel that keeps the order and also
  delivers to its sender: a database's notify, a message broker, a stream.
- You can name the greatest age that a request accepts.

## Approach

Keep a snapshot with its version, and drop it when a newer version is announced. Now and then send
a marker through the same channel. When the marker comes back, everything published before it has
arrived as well. If no change was among it, the snapshot was still current when the marker was
sent. So the greatest possible age is always known, and past a limit the value is really read.

## Baseline implementation

[baseline.py](baseline.py) reads on each request.

## Optimized implementation

[optimized.py](optimized.py), `ProvenSnapshot`, for `asyncio`:

1. `get` returns the snapshot if its greatest possible age is at most `max_age`. Otherwise it reads.
   Callers share a running read, except one that may have missed a change they could know about.
2. The age counts from the start of the read, or from the sending of the last marker that came back.
   One clock is enough; the clocks of source and service are never compared.
3. `changed(version)` makes the next request read. Late and repeated notices do nothing, and an
   older version never replaces a newer one, for example when a replica lags behind.
4. After `channel_lost` nothing is proven, and each request reads. Markers from before a break are
   void. After `channel_up` markers count again only once the value was read anew, because changes
   during the break were not reported.
5. `run(every)` sends the markers. A marker that cannot be sent counts as a lost channel.

## Usage

```python
import asyncio
from velopt.caching import ProvenSnapshot


async def main():
    async def read():
        return 7, {"limit": 100}  # version and value, from one query

    async def send_marker(marker):
        # Publish the marker on the channel. This one returns at once; with a real channel your
        # listener calls marker_returned, changed, channel_up and channel_lost.
        settings.marker_returned(marker)

    async with ProvenSnapshot(read, send_marker, max_age=5) as settings:
        settings.channel_up()  # after the subscription is confirmed
        timer = asyncio.create_task(settings.run(every=1))
        print(await settings.get())  # read from the source
        print(await settings.get(), settings.greatest_age())  # from memory
        settings.changed(8)  # the listener heard of version 8
        print(settings.greatest_age())
        timer.cancel()


asyncio.run(main())
```

Run the example with `velopt demo caching.proven_fresh_snapshot`.

## Benchmark

```bash
velopt bench caching.proven_fresh_snapshot --quick
```

Many requests a second need a value that changes now and then. The channel delivers at once, so the
answers of both variants must be equal. Reads and markers are counted. A read is only a few turns of
the event loop here; a real one also crosses a network.

## Time complexity

O(1) for a proven snapshot. Reads follow the number of changes, breaks and missing heartbeats, not
the number of requests.

## Space complexity

One value, and one number for each marker that is on its way. Markers older than `max_age` are given
up.

## Trade-offs

- Markers are sent also when nobody asks for the value. For a value that is needed once a minute,
  reading it is cheaper.
- With several values, share one channel and one marker timer among them where you can.
- If an old value is never acceptable, not even for a moment, read inside the transaction that uses
  it. A snapshot can always be as old as the notice takes to arrive.

## Limitations

- **Publish the notice in the same transaction as the change.** If it goes out later, a marker can
  overtake it, and that delay adds to the greatest age. If it goes out earlier, requests read until
  the source has the new version.
- The channel must deliver in order. If it can drop messages while it stays connected, call
  `channel_lost` when it says so; otherwise the proof is worth nothing.
- Versions are whole numbers that only grow. If the source starts again from 1, after a restore for
  example, make a new `ProvenSnapshot`.
- `get` raises what `read` raised, even if an old value is held, and `RuntimeError` after
  `aclose()`. `beat` raises what sending raised; `run` goes on. Give `read` a time limit of its own.
- All callers get the same object. Do not change it in place.
- One event loop, not thread-safe. A listener in another thread must use `call_soon_threadsafe`.

## Tests

`tests/caching/proven_fresh_snapshot` holds messages back, loses and repeats them, breaks the
channel and moves a fake clock. A random test checks that no answer is ever older than promised.
Other tests cover lagging replicas, early notices, shared, slow and failed reads, and closing.
