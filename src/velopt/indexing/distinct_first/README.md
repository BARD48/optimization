# Distinct values first

`indexing.distinct_first`

## Problem

A long list of values is normalised and counted: words, host names, product codes. The same few
values come thousands of times, and each time they are normalised again.

## When to use it

- Values repeat a lot, as words, categories and codes do.
- The transformation costs clearly more than a dictionary lookup.
- Only totals per result are needed, not the transformed list.

## Approach

Count the raw values first; the interpreter does that very quickly. Then transform each different
value once and add its count to its result. Several raw values may lead to the same result.

## Baseline implementation

[baseline.py](baseline.py) transforms every occurrence and counts the results.

## Optimized implementation

[optimized.py](optimized.py) tallies the values with `collections.Counter`, whose counting loop runs
in C and which remembers the order of first appearance. It then walks over the different values,
transforms each, and merges the counts.

The results come in the same order as in the plain loop: a result first appears together with the
first of its raw values.

## Usage

```python
from velopt.indexing import transform_counts

counts = transform_counts(["Tea", "tea", "Water", "TEA"], str.lower)
assert list(counts.items()) == [("tea", 3), ("water", 1)]
```

## Benchmark

```bash
velopt bench indexing.distinct_first --quick
```

Words are folded and stripped of accents. `small`, `medium` and `large` repeat words as real text
does; in `all_different` no value repeats, which is the worst case.

## Time complexity

O(n) for the tally and O(d) transformations for d different values, instead of O(n) transformations.

## Space complexity

O(d) for the tally, on top of the results. The baseline needs only the results.

## Trade-offs

- If hardly any value repeats, the tally is extra time and memory for nothing.
- A cheap transformation such as `len` is as quick as the lookup it would save.
- If you need the transformed list as well, keep a dictionary from value to result, or put
  `functools.lru_cache` on the transformation.

## Limitations

- `transform` must depend on its argument alone. A counter, a clock or a random number inside gives
  other results than the plain loop.
- Values that are equal but not the same, such as `1`, `1.0` and `True`, are one value here: the
  first of them is transformed and stands for all.
- Values and results must be hashable; otherwise a `TypeError` is raised.
- An exception from `transform` is passed on, and no counts are returned. The input was read to its
  end by then.
- There is no state between calls; threads may call it.

## Tests

`tests/indexing/distinct_first` compares counts and order with the plain loop on random values, and
checks that each different value is transformed exactly once.
