# Rate from counters

`measurement.rate_from_counters`

## Problem

Each replica of a service has a counter that only grows. The rate of the service seems easy: add the
counters up, subtract the last sum, divide by the time. Then one replica restarts, its counter falls
to zero, and the rate becomes negative. A new replica joins with a large counter, and the graph
shows a peak that never was. One reading fails, and the next one shows another peak.

## When to use it

- A small dashboard, a load test or a script that reads raw counters itself.
- To compute requests, bytes or processor seconds per second over several processes.
- When you have to explain a peak and want to know whether it is real.

## Approach

Take the difference for each replica first and add up afterwards. A counter that became smaller has
restarted. A replica without an earlier reading has no difference yet.

## Baseline implementation

[baseline.py](baseline.py) subtracts sums. When the sum shrinks it reports zero.

## Optimized implementation

[optimized.py](optimized.py):

1. Keeps the last value and its time for each replica.
2. After a restart the value itself is the increase, because the counter began at zero.
3. The first reading of a replica gives no rate, only a starting point. If no replica has one, the
   result is `None`, not zero: unknown is not idle.
4. When a replica missed a reading, its increase is divided by its own, longer time.
5. Each result says how many `replicas` took part, how many are `new` and how many had `resets`.
6. Replicas that were not seen for `forget_after` seconds are dropped, so that names which change
   with every start do not pile up.

## Usage

```python
from velopt.measurement import CounterRate

rate = CounterRate()
print(rate.update({"a": 5_000, "b": 9_000}, at=0))
print(rate.update({"a": 5_100, "b": 9_100}, at=10))
print(rate.update({"a": 40, "b": 9_200}, at=20))
```

## Benchmark

```bash
velopt bench measurement.rate_from_counters --quick
```

While nothing restarts both must give the same rates. `mean_error_percent` is the distance from the
true rate of a simulated fleet with restarts, changes and missed readings.

## Time complexity

O(r) for a reading with r replicas.

## Space complexity

O(r): one value and one time for each replica seen lately.

## Trade-offs

- What was counted between the last reading and a restart is lost, so the rate is too low by at most
  one interval of that replica. Shorter intervals lose less.
- Look at `replicas` too. If one does not answer, the rate falls although the service is fine.
- A monitoring system does this for you. Use it if you have one.

## Limitations

- A replica that restarts and passes its old value within one interval looks as if it had not
  restarted. The increase is then too small.
- Names must be stable and belong to one process. If a load balancer answers with the counter of any
  replica, no arithmetic helps.
- Only for counters that never fall otherwise, not for gauges.
- `ValueError` if the time does not advance, or if a counter is negative or not finite. The state is
  then unchanged.

## Tests

`tests/measurement/rate_from_counters` counts along in a simulated fleet: what is missing in the end
must be explained by restarts and first readings, one interval each. It also covers missed readings,
replicas that come back, forgetting, and refused input.
