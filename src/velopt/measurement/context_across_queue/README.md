# Carry the trace across a queue

`measurement.context_across_queue`

## Problem

A request puts a job into a queue and a worker does the rest. The worker starts a new trace, so the
request and its work cannot be joined, and the minutes the job waited are in neither.

## When to use it

- Work goes through a queue, a job table or an outbox, and you trace requests.
- Retries and waiting time should be visible per request.

Take `measurement.stage_times` for the stages inside one process, and
`concurrency.inherited_priority` to carry the class of a job across a queue; this carries the trace.

## Approach

Store the identity of the current span with the job. In the worker, check it strictly and open the
spans as its children. Record the time in the queue as a span of its own. Without a usable identity
start a new trace and count that.

## Baseline implementation

[baseline.py](baseline.py) stores nothing; every attempt is the root of a new trace.

## Optimized implementation

[optimized.py](optimized.py): `QueueTrace.carrier()` gives a `traceparent` string (the W3C form) and
the time of queueing; `carry_trace(carrier, name, attempt=n)` in the worker; `requeued` for retries,
so that each wait is measured from its own queueing. `missing` and `damaged` count new roots.

## Usage

```python
from velopt.measurement import QueueTrace

spans = []
trace = QueueTrace(spans.append)
with trace.span("request"):
    job = {"file": "a.pdf", **trace.carrier()}

with trace.carry_trace(job, "convert"):
    pass
print([span.name for span in spans], len({span.context.trace_id for span in spans}))
```

## Benchmark

```bash
velopt bench measurement.context_across_queue --quick
```

Jobs with retries through a queue in memory. Both finish the same jobs; only the second joins them
to their requests and records the waits.

## Time complexity

O(1) per job: two random ids and two records.

## Space complexity

Two short strings stored with each job.

## Trade-offs

- The job row grows by about a hundred bytes.
- A job that fans out or batches many requests has no single parent; this joins one.
- The wait is measured with wall clocks of two machines and is only as good as their agreement.
- For a tracing library that already has propagators for your queue, use those.

## Limitations

- Version `00` of `traceparent` only; `tracestate` and baggage are not carried.
- Whoever can write to the queue can name a parent. Use the ids to join traces, never to decide
  rights or what to sample.
- A queueing time that is missing or damaged gives no wait span; a future one gives zero.
- `record` must not raise. `attempt` starts at 1, else `ValueError`.
- The current span is per thread and task; the counters are locked.

## Tests

`tests/measurement/context_across_queue` covers the strict form, parent and child ids, retries,
waits with a fake clock, damaged identities, errors inside a job, threads and tasks.
