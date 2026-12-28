# Cost per success

`measurement.cost_per_success`

## Problem

"CPU seconds divided by requests" went down after a release. Requests had begun to fail, and a
failure is cheap. The same figure also changes when the service was idle for longer, when it was
restarted in between, or when the start-up is included. None of this says what an answer costs.

## When to use it

- You compare versions, sizes of machines or settings by CPU, memory traffic, bytes or money.
- The figures come from counters of a running service: use so far, answers so far.
- Failures, idle time or restarts may differ between the runs.

## Approach

Take the increase of both counters over the measured time, not their value. Take off what the
service uses without load. Divide by successful operations. If there were none, the cost is
undefined.

## Baseline implementation

[baseline.py](baseline.py) divides the value of the counter by all requests, and answers 0 when
there are none.

## Optimized implementation

[optimized.py](optimized.py):

1. A `CounterReading` holds both counters and the time of the reading.
2. The increases between neighbouring readings are added up. If a counter is lower than before, the
   service was restarted, and the new value is the increase.
3. `idle_rate` works out the use per second from readings without load. That rate times the
   duration is subtracted.
4. `cost` is `None`, with a reason, when nothing succeeded, or when less was used than idling alone
   explains.

## Usage

```python
from velopt.measurement import CounterReading, cost_per_success, idle_rate

resting = idle_rate([CounterReading(0, 10.0, 0), CounterReading(100, 12.0, 0)])
load = [
    CounterReading(at=0, used=12.0, successes=0),
    CounterReading(at=60, used=45.0, successes=1_500),
    CounterReading(at=120, used=20.0, successes=900),  # restarted in between
]
found = cost_per_success(load, idle_per_second=resting)
print(f"{found.cost:.4f} CPU seconds for each success, {found.resets} restart")
```

## Benchmark

```bash
velopt bench measurement.cost_per_success --quick
```

Made-up services with a known cost. Without failures, idle use and restarts both variants must
agree. `worst_error_pct` is the largest distance to the known cost for services that have them all.

## Time complexity

O(readings).

## Space complexity

O(readings).

## Trade-offs

- For one short, isolated run with a fresh process, dividing the two numbers is enough.
- More frequent readings lose less at a restart, and cost a little themselves.
- The idle rate assumes that background work goes on under load as it does at rest. Garbage
  collection and housekeeping often do not.

## Limitations

- What was counted between the last reading and a restart is lost.
- A restart after which the counter has already passed its old value cannot be seen.
- The cost of failures is shared by the successes. Report the share of failures next to the cost.
- `ValueError` for fewer than two readings, readings out of order, or a negative idle rate.
- Pure functions: safe in any thread.

## Tests

`tests/measurement/cost_per_success` checks the arithmetic by hand, restarts at random places
against the known truth, idle use, runs without a success, and the arguments.
