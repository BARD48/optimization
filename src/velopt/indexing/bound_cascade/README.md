# Cheap bounds before an exact similarity

`indexing.bound_cascade`

## Problem

Fuzzy matching compares a string with every candidate, or every pair of a list, by an expensive
measure. Most pairs are so different that a glance would do.

## When to use it

- Results below a threshold are thrown away, or only the best one is wanted.
- The exact measure costs far more than comparing lengths or letters.
- No result may be missed. (If misses are acceptable, a hash or n-gram index is faster still.)

## Approach

Put cheap upper bounds in front of the exact measure, cheapest first. If even the bound is below the
limit, the exact value is as well, and need not be known. This cascade never changes the result,
because a bound is never below the exact value.

## Baseline implementation

[baseline.py](baseline.py) computes `difflib`'s ratio for all pairs. It already uses the fact that a
`SequenceMatcher` remembers its second string.

## Optimized implementation

[optimized.py](optimized.py) uses two bounds for the ratio 2 × matches / total length:

1. **Length.** There cannot be more matches than the shorter string has characters.
2. **Characters.** There cannot be more matches than characters in common, order ignored. Each
   string becomes a set of numbered characters ("aba" gives a0, b0, a1), and one set intersection
   counts the common ones, repetitions included.

`similar_pairs` tests both and then compares exactly. `best_match` sorts the candidates by their
bound and compares from the most promising one on; it stops when the next bound cannot beat the best
score.

## Usage

```python
from velopt.indexing import best_match, similar_pairs

names = ["apple pie", "apple pies", "plum cake"]
found = similar_pairs(names, threshold=0.9)
assert [(i, j) for i, j, score in found.pairs] == [(0, 1)] and found.exact == 1

best = best_match("aple pie", names, minimum=0.5)
assert names[best.index] == "apple pie"
```

`length_bound`, `character_bound` and `similarity` can be imported from
`velopt.indexing.bound_cascade.optimized`, to build your own cascade.

## Benchmark

```bash
velopt bench indexing.bound_cascade --quick
```

Near duplicates and best matches among made-up titles, a tenth of them misspelt copies. Pairs,
scores and order are compared; the number of exact comparisons is shown.

## Time complexity

All pairs still pass the bounds: O(n²) steps, each a comparison of lengths or an intersection of
small sets. The exact comparison, quadratic in the string length at worst, runs only for the pairs
that remain. Preparing a string is linear in its length.

## Space complexity

A set of numbered characters per string. This is many times the size of the string itself.

## Trade-offs

- A low threshold lets nearly every pair through, and the bounds are then extra work.
- Long texts in one language use the same letters equally often, so the character bound says
  little about them. It works best for short strings such as names and titles.
- Strings of a few characters are compared as fast as their bounds.
- The number of pairs still grows with the square of the list. For long lists, find candidates by
  shared keys first.

## Limitations

- The scores are `SequenceMatcher(None, a, b, autojunk=False).ratio()`. This measure depends on the
  order of its arguments: `best_match` uses (candidate, query), `similar_pairs` (later, earlier).
- `ValueError` is raised for a limit outside 0 to 1. Two empty strings have the similarity 1.
- `best_match` returns `index=None` if nothing reaches the minimum.
- There is no state between calls; threads may call both functions.

## Tests

`tests/indexing/bound_cascade` checks on random strings that no bound is below the exact value,
compares both functions with the baseline for many limits and with ties, and counts the exact
comparisons.
