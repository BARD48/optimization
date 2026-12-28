# From requests per second to people

`measurement.people_from_rate`

## Problem

A load test reports a rate, reached by some number of clients that never pause. The rate, or the
number of clients, is then quoted as the number of users the system carries. It is off by the whole
time people spend reading and thinking.

## When to use it

- Capacity has to be told in people: sizing, planning, cost per user.
- You know or can record how long people pause between two requests.

Take `measurement.open_loop` to produce the rate and latency figures themselves; this turns them
into people.

## Approach

One person occupies a cycle of answer time plus pause and sends one request in it. By Little's law a
unit that sustains a rate carries `rate × (answer + pause)` people; plan with a share of that, and
say what was measured and what was assumed.

## Baseline implementation

[baseline.py](baseline.py) reports the number of clients of the load test as people.

## Optimized implementation

[optimized.py](optimized.py): `people_per_unit(rate, answer_seconds, pauses=..., efficiency=...,
saturated=..., within_latency_limit=...)`. The median pause gives the figure, the shortest and
longest the range. An unsaturated rate gives a lower bound, a missing record an assumption, a broken
latency limit no figure at all. `units_for(population)` rounds up.

## Usage

```python
from velopt.measurement import people_per_unit

estimate = people_per_unit(
    12.0,
    1.5,
    pauses=[8, 25, 40, 90],
    efficiency=0.7,
    saturated=True,
    within_latency_limit=True,
)
print(estimate)
print(estimate.units_for(2000), estimate.units_for(2000, cautious=True))
```

## Benchmark

```bash
velopt bench measurement.people_from_rate --quick
```

A simulated server in virtual time: the rate is measured with clients that do not pause, then the
predicted number of people is put on it. `capacity_used` and `answer_s` show whether it was right.

## Time complexity

O(number of recorded pauses).

## Space complexity

O(number of recorded pauses).

## Trade-offs

- The figure is only as good as the pause. Record it; an assumed one can be off several times.
- People are not spread evenly: peaks need more than the average says. `efficiency` is the margin
  for that, chosen by you.
- The range from smallest to largest pause is wide when one gap is extreme.

## Limitations

- "People" are those active at the same time, not registered users.
- One request type; with a mix, use the mix's rate and pause.
- The pause is between an answer and the next request of the same person.
- `ValueError` for negative or infinite numbers, no pause at all or efficiency outside (0, 1];
  `VoidEstimate` when units are asked of a void estimate. Pure functions, safe from any thread.

## Tests

`tests/measurement/people_from_rate` checks the arithmetic and every mark, and compares the figure
with a closed-loop simulation in virtual time.
