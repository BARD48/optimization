# Sweep over the share of repeats

`measurement.repeat_share_sweep`

## Problem

The benchmark of a cache asks a hundred questions, each twice. The cache wins. In real use one
request in twenty is a repeat, and there the cache makes everything slower. Nobody lied; the
workload had one share of repeats, and it was the wrong one.

## When to use it

- A cache, a memo or any other reuse is compared with doing the work again.
- The share of repeats in real use is unknown, or differs between users.
- A benchmark shall be useful to people with other workloads.

## Approach

Vary the share of repeats from zero upwards and leave everything else alone. Report the overhead at
zero and the share from which on the cache pays. That number can be compared with any log.

## Baseline implementation

[baseline.py](baseline.py) runs one workload, half of it repeated.

## Optimized implementation

[optimized.py](optimized.py):

1. `repeat_trace` makes a list of keys with *exactly* the wanted number of repeats, at random places
   and from a seed.
2. `sweep` runs both arms on the same trace, one after the other, and changes their order every
   round.
3. For each share it takes the median of the cost ratios.
4. `crossing` is where the ratio falls below one for good, interpolated between two points.

## Usage

```python
from velopt.measurement import sweep


def without(trace):  # return the cost of the whole trace: seconds, calls, money
    return 10 * len(trace)


def with_cache(trace):  # must begin with an empty cache
    seen, cost = set(), 0
    for key in trace:
        cost += 2 if key in seen else 13  # a lookup, or a lookup, the work and a store
        seen.add(key)
    return cost


result = sweep(without, with_cache)
for point in result.points:
    print(f"{point.share:.0%} repeats: {point.ratio:.2f}")
print(f"pays from {result.crossing:.0%} repeats on")
```

| Argument | Meaning |
|---|---|
| `shares` | shares of repeats to test, from 0 upwards |
| `count` | requests in each trace |
| `rounds` | traces for each share |

## Benchmark

```bash
velopt bench measurement.repeat_share_sweep --quick
```

Made-up caches for users whose share of repeats is known. For users like the one workload both ways
must give the same advice; `wrong_advice` counts errors for all others.

## Time complexity

`2 * rounds * len(shares)` runs of a trace.

## Space complexity

O(`count`) for a trace.

## Trade-offs

- It takes many more runs than one workload. If the real log is at hand, replay it instead, see
  `measurement.trace_replay`, or count its repeats with `measurement.cache_value_bound`.
- With costs that are known, the crossing can be computed: `break_even` in
  `measurement.cache_value_bound`. The sweep measures what the costs really are.

## Limitations

- **Each arm must start with an empty cache.** Otherwise keys of earlier traces hit.
- Repeats go back to any earlier key with the same chance. A small cache does better in real life,
  where most repeats follow soon.
- Keys are numbers from 0 on. Build your requests from them, and make them differ in what the cache
  looks at.
- An arm that measures time has noise. Raise `rounds`, and mistrust a crossing where the ratios are
  close to one over a wide range.
- `ValueError` for shares that do not start at 0 and rise, for a share that the number of requests
  cannot hold, and for costs that are not above zero.

## Tests

`tests/measurement/repeat_share_sweep` counts the repeats in generated traces, compares the crossing
with the one computed from known costs, and covers order, seeds, noise, both extremes and errors.
