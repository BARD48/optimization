# Bounded stream statistics

`memory.bounded_stream_stats`

## Problem

To report a count, a mean, a spread and the largest values, a program collects all values in a list
first. The list grows with the stream, for a result of a few numbers.

## When to use it

- Long or endless streams: response times, sizes, sensor values, columns of large files.
- Several workers each see a part, and their results have to be combined.

## Approach

Carry only what the result needs and update it with every value. Welford's method does this for the
variance without losing precision, and a small heap does it for the largest values.

## Baseline implementation

[baseline.py](baseline.py) builds the list and uses the `statistics` module, or with `exact=False`
quicker floating point sums.

## Optimized implementation

[optimized.py](optimized.py), `RunningStats`:

1. `add(value)` updates count, mean, sum of squared distances, extremes and, with `top=k`, a heap of
   the `k` largest values.
2. `merge(other)` combines two partial results as if one had seen both streams.
3. What is not defined is `None`: the mean of nothing, the variance of one value.

## Usage

```python
from velopt.memory import RunningStats

stats = RunningStats(top=2)
for value in (12.0, 15.5, 11.0, 90.0):
    stats.add(value)
print(stats.count, stats.mean, stats.deviation, stats.maximum, stats.largest())

night = RunningStats([10.0, 11.0], top=2)
print(stats.merge(night).count)
```

Run the example with `velopt demo memory.bounded_stream_stats`.

## Benchmark

```bash
velopt bench memory.bounded_stream_stats --quick
```

The same numbers are summarised from a list in two ways and in one pass. Counts, extremes and largest
values must be equal, mean and variance equal to nine digits.

## Time complexity

O(1) for each value, O(log k) when it enters the `k` largest.

## Space complexity

A few numbers and the `k` largest values, however long the stream is.

## Trade-offs

- The method runs in Python for every value. If the values are in memory anyway, floating
  point sums over the list are about as quick, and NumPy is far quicker. The gain is the memory.
- Median and other percentiles need more than this. Use a histogram with fixed borders, or a sketch.
- Keeping many largest values makes the heap the main cost. For a large `k`, sort instead.

## Limitations

- The result is floating point. It agrees with `statistics` to many digits, not to the last one.
- NaN and infinities raise `ValueError` with the number of the value; the summary stays as it was.
- `merge` keeps the smaller `top` of the two sides.
- One instance belongs to one thread. Give each worker its own and merge them.

## Tests

`tests/memory/bounded_stream_stats` compares with the `statistics` module on random and on difficult
numbers, merges at every split, and covers empty input, one value, ties and refused values.
