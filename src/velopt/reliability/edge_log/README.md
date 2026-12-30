# Logging at the edges of a state

`reliability.edge_log`

## Problem

When a dependency is down, each request finds out and logs it. Thousands of equal lines hide the
two that matter, when it began and when it ended, and writing them costs time in the worst moment.

## When to use it

- The same bad state is met again and again: a cache that is unreachable, a feature that is running
  degraded, a disk that is nearly full.
- You want to know when it began, how long it lasted and how often it was met.

## Approach

Log the change into the bad state, then a summary at every n-th report or after an interval, then
the recovery with its duration. Each summary says how many reports came since the last line.

## Baseline implementation

[baseline.py](baseline.py) logs every report. It remembers nothing, so it cannot say that a success
is a recovery.

## Optimized implementation

[optimized.py](optimized.py) keeps one small record for each key that is degraded right now: when
the phase began, when it was last mentioned, how many reports came and how many of them were already
counted in an event. A success for a key without a record returns after one dictionary look-up.

## Usage

```python
from velopt.reliability import EdgeReporter

reporter = EdgeReporter(print, every=100, interval=60)
for _ in range(250):
    reporter.degraded("cache", "connection refused")  # 3 lines for 250 reports
reporter.recovered("cache")  # one line, with the count and the duration
reporter.recovered("cache")  # nothing new, no line
```

Without `emit`, events go to the module's logger. Run the example with
`velopt demo reliability.edge_log`.

## Benchmark

```bash
velopt bench reliability.edge_log --quick
```

The same requests are served with both, and both write through the same logger into memory. The
number of failures that can be read from each log must be equal for every component. The number of
lines is reported.

## Time complexity

O(1) for a report. An event costs whatever `emit` costs.

## Space complexity

One record for each key that is degraded at the moment.

## Trade-offs

- Single failures are no longer in the log one by one. If you need each of them with its own
  context, count here and store the details elsewhere, for a sample of the requests.
- The interval is looked at when a report comes. There is no thread and no timer: if nothing asks
  for the broken component any more, no summary appears until `recovered` or `flush`.
- When failures are rare, there is little to save.
- Records that somebody looked at something can be limited in a related way, to one for each
  person, object and time window. Records of changes cannot: each change is a fact of its own.
  `EdgeReporter` is not made for this; its keys are few.

## Limitations

- Use a small fixed set of keys, such as names of components, and put varying text into `detail`.
  A key made from a request id would be a new phase each time.
- A change of `detail` is not an edge. Put the cause into the key if it matters.
- Reports of a phase that has not ended are missing from the log after a crash. Call `flush()` at a
  normal shutdown.
- Thread-safe. `emit` runs under the reporter's lock, so that events keep their order: a slow one
  holds up other reports. Its exceptions reach the caller, and that event is not repeated.

## Tests

`tests/reliability/edge_log` covers edges, both kinds of summary, the duration with an injected
clock, `flush`, an `emit` that fails or reports itself, and complete counts with many threads.
