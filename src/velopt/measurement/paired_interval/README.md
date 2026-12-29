# Interval for a paired ratio

`measurement.paired_interval`

## Problem

"The new version takes 0.96 of the time" is one number from a handful of noisy runs. The next
handful gives another one. Without a range nobody can tell whether the true value might as well be
1.02.

## When to use it

- You have the costs of two variants, measured in pairs of neighbouring runs.
- The difference is small enough for noise to matter.
- A report or a gate needs "between ... and ..." instead of one figure.

## Approach

Draw the pairs again, with replacement, many times, and look at how much the mean ratio moves
(bootstrap). For the direction alone, count how many pairs point each way and compare with coin
flips (sign test).

## Baseline implementation

[baseline.py](baseline.py) divides one mean by the other.

## Optimized implementation

[optimized.py](optimized.py):

1. Takes the logarithm of each pair's ratio. A pair measured during a slow moment counts as much as
   any other, and half and double are equally far from 1.
2. Draws as many pairs as there are, with replacement, and averages. This is repeated `resamples`
   times with a seeded generator.
3. Cuts off the same share at both ends of the sorted averages. What is left is the interval.
4. `sign_test` adds up the exact binomial probabilities with whole numbers.

## Usage

```python
from velopt.measurement import paired_bootstrap, sign_test

reference = [10.2, 10.9, 9.8, 12.1, 10.4, 10.1, 11.7, 10.0]
candidate = [9.7, 10.1, 9.5, 11.4, 9.9, 9.8, 11.0, 9.6]
found = paired_bootstrap(reference, candidate)
print(f"{found.ratio:.3f}, between {found.low:.3f} and {found.high:.3f}, clear: {found.clear}")
print("chance of such agreement without a difference:", sign_test(reference, candidate))
```

`compare(...)` of `measurement.mirrored_order` returns such pairs in its `samples`. If the speed of
every run was recorded and differs between the variants, see `measurement.speed_covariate`.

## Benchmark

```bash
velopt bench measurement.paired_interval --quick
```

Simulated pairs with a known true ratio and a level that changes from pair to pair. Both variants
must estimate about the same ratio; `contains_truth` counts how many statements include the true
one. The time is secondary: it shows what the repeated drawing costs.

## Time complexity

O(resamples × pairs) for the interval, O(pairs) steps on whole numbers of up to `pairs` bits for the
sign test.

## Space complexity

O(resamples + pairs).

## Trade-offs

- The interval describes the pairs you have. If all of them ran in one lucky process, repeat in new
  processes; no arithmetic replaces that.
- For a difference of several times it adds nothing.
- The sign test ignores how large the differences are. It needs more pairs, and no assumption.

## Limitations

- With few pairs, below about fifteen, the interval is somewhat too narrow. Fewer than five are
  refused.
- Pairs must not depend on one another. A drift over the whole run is fine as long as it hits both
  halves of a pair alike.
- `ValueError` for lists of different length, costs that are not positive, or impossible options.
- `sign_test` answers 1.0 when all pairs are equal or there are none.
- Pure functions with a generator of their own: safe in any thread, and repeatable.

## Tests

`tests/measurement/paired_interval` checks on simulated pairs that intervals contain the true ratio
about as often as promised, that a level shared by a pair cancels, the sign test against values
worked out by hand and by counting all outcomes, repeatability, and the arguments.
