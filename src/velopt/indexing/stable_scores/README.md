# Scores that do not depend on the order of adding

`indexing.stable_scores`

## Problem

Floats are rounded after each addition, so the same terms added in another order give a sum that
differs in its last bits. Two items that deserve the same score then swap their places from run to
run, because threads finish, sets are walked through or shards answer in another order.

## When to use it

- Scores are sums of parts that arrive in no fixed order.
- Equal requests must have equal rankings, for a cache, a list with pages or a comparison of runs.

## Approach

If the terms are at hand, add them without intermediate rounding: the result depends on the terms
alone. If only finished scores are at hand, sort by a rounded score and let a unique key decide
among those that have become equal.

## Baseline implementation

[baseline.py](baseline.py) adds the terms as they come and sorts by the sum.

## Optimized implementation

[optimized.py](optimized.py):

- `stable_sum` uses `math.fsum`, which keeps the exact sum and rounds once. If a partial sum is too
  large for a float, which also depends on the order, the sum is computed with fractions. Negative
  zero becomes zero.
- `rank_key` rounds to a number of significant digits, so it works for large and for small scores,
  and returns a tuple of the negated score and the tie-break.

## Usage

```python
from velopt.indexing import rank_key, stable_sum

assert 0.1 + 0.2 + 0.3 != 0.3 + 0.2 + 0.1
assert stable_sum([0.1, 0.2, 0.3]) == stable_sum([0.3, 0.2, 0.1])

scores = {"b": 0.1 + 0.2 + 0.3, "a": 0.3 + 0.2 + 0.1, "c": 0.9}
assert sorted(scores, key=lambda name: rank_key(scores[name], name)) == ["c", "a", "b"]
```

## Benchmark

```bash
velopt bench indexing.stable_scores --quick
```

The same items are ranked several times, with the terms of each score in another order each time.
The scores must agree up to rounding errors. `different_rankings` is the point: it should be one.

## Time complexity

`stable_sum` is O(n) for terms of similar size, `rank_key` O(1). Sorting is unchanged.

## Space complexity

`stable_sum` holds the terms in a list. `rank_key` makes one tuple for each item.

## Trade-offs

- Prefer `stable_sum`. It removes the cause and has no borders.
- `rank_key` formats a number as text to round it, which costs more than the addition of a few
  terms.
- If the terms can be put into a fixed order at no cost, adding them in this order is enough on one
  machine.
- Where the order among equal scores does not matter to anybody, neither is needed.

## Limitations

- **Rounding moves the problem to its borders.** Two scores that lie on the two sides of a border,
  such as 0.12345678949999 and 0.12345678950001 with nine digits, stay different although they are
  nearly equal. With errors in the last bits and nine digits this is rare, but it happens.
- Too few digits make scores equal that are not. The order among them is then that of the
  tie-break.
- `stable_sum` cannot repair terms that differ themselves, for example because they were computed
  with another library or on another processor.
- `stable_sum` raises `ValueError` for NaN and infinite terms and `OverflowError` for a sum beyond
  the range of a float. `rank_key` raises `ValueError` for NaN; infinite scores are fine.
- Pure functions, safe for any number of threads.

## Tests

`tests/indexing/stable_scores` checks all orders of small sets of terms and random orders of large
ones, terms of extreme size, the ranking for each permutation, the border of the rounding, and the
values that are refused.
