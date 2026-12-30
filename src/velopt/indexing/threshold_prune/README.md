# Stop scoring below the threshold

`indexing.threshold_prune`

## Problem

A score is the sum of several signals, and only items above a threshold are kept. Every signal is
computed for every item, also when the first ones already show that the item cannot get there.

## When to use it

- The score is a sum, and each summand has a known maximum.
- At least one part is expensive, and cheap parts come before it.
- Most items end below the threshold.

## Approach

Let every part declare the most it can add. After each part compare "sum so far + everything that
could still come" with the threshold. If even that is not enough, drop the item.

## Baseline implementation

[baseline.py](baseline.py) adds up all parts and compares at the end.

## Optimized implementation

[optimized.py](optimized.py):

1. Computes once, for each part, what the later parts can add together, and from that the least sum
   an item needs after this part.
2. Computes the parts in the given order and leaves the item as soon as its sum is lower.
3. Checks every value against its declared maximum. A part that gives more makes the bound wrong
   and may already have cost results, so this is an error (`BoundError`) and never ignored.

The bound includes a tiny margin for rounding; whether an item is kept is always decided by the full
sum, computed as in the baseline.

## Usage

```python
from velopt.indexing import ScorePart, score_above

parts = [
    ScorePart("starts alike", 2.0, lambda word: 2.0 if word.startswith("ap") else 0.0),
    ScorePart("short", 1.0, lambda word: 1.0 / len(word)),
]
found = score_above(["apple", "pear", "apricot"], parts, threshold=2.0)
assert [item for item, score in found] == ["apple", "apricot"]
```

## Benchmark

```bash
velopt bench indexing.threshold_prune --quick
```

Titles are scored by shared words, equal beginnings and a slow character comparison. Items and
scores must be equal; the number of slow comparisons is shown.

## Time complexity

The worst case is unchanged: all parts for all items. Otherwise each part is computed only for the
items that can still reach the threshold.

## Space complexity

O(p) for p parts, and the results.

## Trade-offs

- The order of the parts decides the gain: cheap parts with a high maximum first.
- Generous maxima prune nothing. Use the real ones.
- If most items pass, or if all parts are cheap, the checks are extra work.
- You learn the score only of items that pass, so a histogram of all scores is not possible.

## Limitations

- `BoundError` (a `ValueError`) is raised when a part returns more than its maximum or NaN. It can
  be noticed only where the part is computed. Test the maxima on full scores as well.
- `ValueError` is raised for a maximum or a threshold that is infinite or NaN.
- Penalties need a maximum of 0 or less and are parts like all others.
- Exceptions from a part are passed on. The function keeps no state; threads may call it.

## Tests

`tests/indexing/threshold_prune` compares results with full scoring on random parts, including
penalties and thresholds hit exactly, counts the calls of late parts, and checks that a broken
maximum is reported.
