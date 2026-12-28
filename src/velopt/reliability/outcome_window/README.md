# Health from a window of outcomes

`reliability.outcome_window`

## Problem

A status that follows every single outcome switches with each stray failure. A status computed from
totals since the start does the opposite: after a long good past, a complete outage hardly moves the
share of failures, and after a long outage the recovery is not seen either.

## When to use it

- A health page, a circuit breaker or a router must decide whether a dependency works *now*.
- Outcomes come often enough that the last few dozen describe the present.

## Approach

Keep the last N outcomes only. Judge nothing before a minimum sample exists. Use two thresholds: a
high share of failures to call it failing, a clearly lower one to call it healthy again.

## Baseline implementation

[baseline.py](baseline.py) counts successes and failures since the start and compares their share
with one threshold.

## Optimized implementation

[optimized.py](optimized.py) keeps a ring of one byte per outcome and a running count of the
failures in it. A new outcome replaces the oldest one: the count changes by the difference of the
two, so nothing is ever recounted. `record` returns the new health to the one caller whose outcome
changed it, and `None` to everybody else.

## Usage

```python
from velopt.reliability import Health, OutcomeWindow

window = OutcomeWindow(20, minimum=5, fail_at=0.5, recover_at=0.1)
for _ in range(8):
    if window.record(ok=False) is Health.FAILING:
        print("stop sending requests there")  # printed once
print(window.state())
```

Run the example with `velopt demo reliability.outcome_window`.

## Benchmark

```bash
velopt bench reliability.outcome_window --quick
```

Both ways watch the same history: a long good phase with stray failures, an outage and a recovery.
They must agree on the number of outcomes and on the final health. Reported are the false alarms and
how many outcomes of the outage passed before it was noticed.

## Time complexity

O(1) for each outcome, whatever the size of the window.

## Space complexity

One byte for each outcome in the window.

## Trade-offs

- A little more work for each outcome than two counters.
- A larger window is steadier and slower to notice a change. `minimum` delays the first judgement.
- The window counts outcomes, not time. When calls are rare, its content may be old; call `reset()`
  after a long pause or choose a smaller window.

## Limitations

- One process. Several processes each have their own opinion.
- Thresholds that do not satisfy `0 <= recover_at < fail_at <= 1`, or a `minimum` outside
  `1..size`, raise `ValueError`.
- Thread-safe: every method takes a short lock and none of them waits for anything else, so they
  may be called from async code.

## Tests

`tests/reliability/outcome_window` compares every status with a recount of the last N outcomes over
random histories, and covers the minimum sample, both thresholds, a window of one, and many threads
of which exactly one sees each change.
