# Mergeable histogram

`measurement.mergeable_histogram`

## Problem

Every replica reports its p95, and a dashboard shows the mean of them. That number is not the p95 of
the service, nor of anything else: a slow replica with little traffic weighs as much as a busy one.
The exact way needs every single value in one place.

## When to use it

- Several processes or machines measure the same thing and you want one percentile over all.
- Percentiles are wanted later over other groups: per hour, per day, per region.
- The number of values is too large to keep.

## Approach

Counts can be added up, percentiles cannot. Sort values into buckets whose bounds grow by a constant
factor. Every value in a bucket is then within a known relative error of one representative, and all
processes use the same bounds.

## Baseline implementation

[baseline.py](baseline.py) has both usual ways: `mean_of_percentiles`, and `pooled_percentile`,
which collects and sorts all values.

## Optimized implementation

[optimized.py](optimized.py):

1. The growth factor follows from the wanted error. The bucket of a value is a logarithm, a
   multiplication and a rounding.
2. Counts live in one typed array of fixed length. Values below and above the range have a bucket of
   their own at each end.
3. `merge` adds arrays; it refuses histograms with other bounds.
4. `quantile` walks to the bucket that holds the wanted rank and returns its representative, kept
   within the exact minimum and maximum.
5. `as_dict` and `from_dict` carry a histogram to another process as JSON.

## Usage

```python
from velopt.measurement import Histogram

first, second = Histogram(error=0.01), Histogram(error=0.01)
for milliseconds in (12, 15, 11, 240):
    first.add(milliseconds / 1000)
second.add(0.9)

service = Histogram(error=0.01)
service.merge(first, second)
print(service.count, "values, p95:", service.quantile(0.95), "mean:", service.mean)
```

| Argument | Meaning |
|---|---|
| `error` | largest relative error of a quantile, such as 0.01 |
| `lowest` | values up to here share one bucket |
| `highest` | values above are answered with the exact maximum |

## Benchmark

```bash
velopt bench measurement.mergeable_histogram --quick
```

Nine fast replicas and a slow one with little traffic. All variants must agree about a single
replica within the histogram's error; `error_pct` is the distance to the p95 of all values.

## Time complexity

O(1) for each value. O(buckets) for `merge` and `quantile`. Sorting all values is O(n log n).

## Space complexity

O(log(highest / lowest) / error), independent of the number of values.

## Trade-offs

- Counting in Python costs more per value than appending it to a list. The gain is the fixed size
  and that the result can be merged.
- A smaller error or a wider range means more buckets, for every histogram you keep.
- For one process and a few thousand values, keep them and sort.

## Limitations

- Numbers from 0 up only; negative, infinite and undefined ones raise `ValueError`.
- Percentiles are nearest rank, without interpolation. An empty histogram answers `None`.
- `total` is a sum of floating-point numbers: its last digits depend on the order.
- Not safe for threads. Give each thread its own histogram and merge.
- Counters are 64 bit; more than 2^64 - 1 values in one bucket raise `OverflowError`.

## Tests

`tests/measurement/mergeable_histogram` checks on random and hard data that merged histograms equal
a single one of all the data, that every quantile keeps the promised error, the ends of the range,
the round trip through JSON, and the errors.
