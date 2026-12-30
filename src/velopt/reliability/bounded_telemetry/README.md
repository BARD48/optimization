# Bounded telemetry

`reliability.bounded_telemetry`

## Problem

Metrics, traces and log records are collected in a list, and whoever fills a batch sends it. While
the collector is slow, requests wait for it. While it is down, the list grows until memory is
gone. At the stop, the last flush hangs until the process is killed.

## When to use it

- A service sends events to something it does not depend on: a metrics, tracing or log collector,
  usage statistics.
- Losing some events is acceptable; slowing down or stopping the service because of them is not.

## Approach

Put a bounded buffer in between. Adding is an append. One thread sends batches. When the buffer is
full, new items are dropped and counted. Flushing and closing have a deadline.

## Baseline implementation

[baseline.py](baseline.py) is a list that sends a batch as soon as it is full, in the thread of the
caller.

## Optimized implementation

[optimized.py](optimized.py):

1. `add` takes a lock for the length of an append. If the buffer is full or closed, it counts the
   item in `dropped` and returns `False`. It never waits for the collector, because the thread calls
   `send` without holding the lock.
2. The thread wakes when a batch is full, when `interval` has passed or when a flush is asked for,
   and takes at most one batch at a time, oldest items first.
3. An error of `send` costs one batch. It is counted in `failed`, and the thread goes on.
4. `close(timeout)` lets the thread go on sending until the deadline and then drops the rest. If
   `send` hangs, `close` returns anyway, and the thread ends when `send` does.

## Usage

```python
from velopt.reliability import TelemetryBuffer

received = []
buffer = TelemetryBuffer(received.extend, capacity=10_000, batch=500, interval=1.0)
buffer.add({"event": "started"})
buffer.flush(timeout=1)
print(buffer.close(timeout=2), received, buffer.dropped)
```

`received.extend` stands for a function that sends a list to the collector. Run the example with
`velopt demo reliability.bounded_telemetry`.

## Benchmark

```bash
velopt bench reliability.bounded_telemetry --quick
```

The collector sleeps a little for each batch. Both variants must deliver the same items in the same
order. The figures to look at are `longest_add_us`, the worst delay of a caller, and `all_adds_ms`,
the time all adds took together. The wall time includes the delivery and is about the same.

## Time complexity

O(1) for `add`; O(n) for sending n items.

## Space complexity

O(capacity). The baseline has no limit.

## Trade-offs

- Items are lost when the buffer is full and when the process is killed. For events that must
  not be lost, write them to a database or a durable queue instead.
- The newest items are dropped, not the oldest, so what arrives is a gapless beginning. For data of
  which only the latest value matters, keep that value instead of a queue.
- It costs one thread. If the collector is a local file or a socket that never blocks, sending
  directly is simpler.

## Limitations

- `send` runs on a thread of its own and needs its own time limit: a thread cannot be interrupted.
- Failed batches are not sent again. If `send` retries, it holds up the batches behind it.
- Every method is safe from any thread. In a coroutine, `add` is fine; run `flush` and `close` in
  a thread, because they wait. Do not call `close` from inside `send`.
- The thread does not exist in a forked child. Create the buffer after the fork.
- `ValueError` is raised for a batch larger than the capacity and for an interval that is not
  positive. Always call `close`, or use `with`; nothing is sent at the exit of the interpreter.

## Tests

`tests/reliability/bounded_telemetry` uses collectors that hang, fail and are slow. It checks the
order, the counters under several adding threads, that adding goes on while the collector hangs,
that closing returns in time, that nothing is sent after the deadline, and that no thread is left.
