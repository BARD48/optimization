# Cutting vectors to a prefix

`vectors.truncate`

## Problem

Some models put the most important information into the first components, so that a prefix of the vector is a
smaller vector of nearly the same use. Programs often carry the full vector through storage, transport and
comparison all the same, or cut it at the very end. Others cut it and forget that the prefix no longer has
length one.

## When to use it

- The model is documented to support shorter vectors (nested or Matryoshka representations).
- Storage, index size or the time of comparisons matters more than the last bit of quality.

## Approach

Cut first, then do the rest of the work on what is left, and scale the prefix to length one in the same
step.

## Baseline implementation

[baseline.py](baseline.py) copies and normalises the full vector, takes the first components and normalises
them again.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks `dims` against the vector. A vector that is too short is an error and is not filled up.
2. Copies only the kept components and refuses values that are not finite.
3. Scales them with the length from `math.hypot`, also for extreme values.

`dims=None` cuts nothing. There is no default: cutting is the caller's decision.

## Usage

```python
import math

from velopt.vectors import truncate

short = truncate([0.6, 0.8, 0.1, 0.05], 2)
assert len(short) == 2 and math.isclose(math.hypot(*short), 1.0)
assert truncate([3.0, 4.0, 12.0], 2, renormalize=False) == [3.0, 4.0]
assert truncate([3.0, 4.0, 12.0], None) == [3.0, 4.0, 12.0]
```

| Argument | Meaning |
|---|---|
| `dims` | the number of components to keep, or `None` for all |
| `renormalize` | scale the result to length one; default `True` |

Run the example with `velopt demo vectors.truncate`.

## Benchmark

```bash
velopt bench vectors.truncate --quick
```

A quarter of the components is kept. The results are compared within a relative tolerance of 1e-12, since the
baseline rounds once more.

## Time complexity

O(k) for k kept components, against O(n) for the whole vector. Everything that follows works on k components,
too: that is the larger part of the gain.

## Space complexity

A list of k floats.

## Trade-offs

- A shorter vector is less precise. Measure the quality of your search with your own data before you choose
  `dims`.
- If the vector comes from a service that can shorten it, let the service do it: the digits need not be sent.
- If the vector arrives as text, `vectors.convert_kept_only` does not even convert the rest.

## Limitations

- **For vectors of models that were not trained for it, the result is meaningless**, and nothing here can
  detect that.
- Vectors cut to different lengths cannot be compared with each other. Store `dims` with them.
- `ValueError` is raised if `dims` is larger than the vector, if the prefix is all zero, or if it holds NaN or an
  infinity. Components that are cut off are not looked at.
- Pure and safe in threads. It does not wait.

## Tests

`tests/vectors/truncate` compares prefixes with the baseline, checks the length of the result for ordinary and
extreme values, and covers all refusals and the case in which nothing is cut.
