# Score new items only

`indexing.new_items_only`

## Problem

A search works in passes. When the first results are poor, it widens the pool and ranks again. The
second pass scores the whole pool, although most of it is the pool of the first pass and the
expensive scores are already known.

## When to use it

- The same query ranks overlapping pools: a wider search, a rewritten one, a second source.
- Scoring is expensive: a model, a remote call, a long comparison.
- An item's score does not depend on the other items scored with it.

## Approach

Remember the score of every item for the length of the query. In each pass, score only the items
that have none, and then rank old and new together. If a pass brings nothing new, there is no call
at all.

## Baseline implementation

[baseline.py](baseline.py) passes the whole pool to the scorer each time.

## Optimized implementation

[optimized.py](optimized.py):

1. Lists the pool's items by identity, each once.
2. Passes those without a score to the scorer in a single call, and checks that it gets one number
   for each.
3. Sorts the pool by score. Equal scores keep the order of the pool, as in the baseline.

## Usage

```python
from velopt.indexing import Rescorer

calls = []


def score_many(items):
    calls.append(list(items))
    return [len(item) for item in items]


rescorer = Rescorer(score_many)
rescorer.rank(["pear", "fig"])
assert rescorer.rank(["fig", "pear", "cherry"]) == [("cherry", 6), ("pear", 4), ("fig", 3)]
assert calls == [["pear", "fig"], ["cherry"]]
```

## Benchmark

```bash
velopt bench indexing.new_items_only --quick
```

Three passes: a pool, the same with a quarter more, and the same items in another order. All
rankings must be equal; the number of scored items is shown.

## Time complexity

One score per different item over all passes, instead of one per item and pass. Sorting is
O(n log n) in each pass, as before.

## Space complexity

One number per different item, as long as the object lives.

## Trade-offs

- With a single pass, or with pools that do not overlap, nothing is saved.
- The scores must be comparable item by item. A scorer that normalises over its batch (the best gets
  1, or all add up to 1) gives other numbers for another batch, and mixing them is wrong. Use its
  raw scores.
- A larger batch may be scored more efficiently. If a pass has only a few new items, the call can
  cost nearly as much as a full one.

## Limitations

- One `Rescorer` per query. Reusing it for another query returns the scores of the first.
- The first score of an item stays. If the item's content changes, give it another identity.
- `ValueError` is raised if the scorer returns a wrong number of scores or a NaN. After an error
  nothing of that call is remembered, and the pass can be repeated.
- Identities must be hashable.
- Not safe for concurrent use: put a lock around it, or use one per task.

## Tests

`tests/indexing/new_items_only` compares the rankings of random pools with scoring everything,
checks what is passed to the scorer, and covers errors, repeated items and ties.
