# Ties at the cut

`indexing.boundary_ties`

## Problem

A source ordered by score alone may return rows with equal scores in any order. If such a group lies
across the cut at k, another member of it is in the answer each time. Results change between two
equal requests, pages overlap, and tests fail now and then.

## When to use it

- The index or service orders by score only, and a second key cannot be added to it.
- Equal scores are common: rounded scores, counts, stars, dates.
- Equal requests must have equal answers, for a cache, a test or a list with pages.

## Approach

Do not cut in the middle of a tie. Read on while the score stays that of the last row, then order by
score and a unique key, and cut. Set a limit for the reading and say so when it was reached.

## Baseline implementation

[baseline.py](baseline.py) has two ways: `cut_at_k` takes the first k rows, and `order_everything`
reads all rows and orders them, which is right and reads the whole source.

## Optimized implementation

[optimized.py](optimized.py):

1. Takes k rows and remembers the score of the last one.
2. Goes on while the next row has the same score, for at most `max_extra` rows.
3. Sorts what it has by falling score and rising key, and returns the first k.
4. Checks on the way that the scores fall and that none is NaN, because the result would be wrong
   without a sign otherwise.

## Usage

```python
from velopt.indexing import top_k_with_ties

rows = [(9, "ann"), (7, "eve"), (7, "bob"), (7, "dan"), (5, "gil")]  # ordered by score only
found = top_k_with_ties(iter(rows), 2, score=lambda row: row[0], key=lambda row: row[1])
assert found.rows == [(9, "ann"), (7, "bob")]
assert found.complete and found.read == 5
```

With a database, use a server-side cursor on `ORDER BY score DESC` that fetches a few rows at a
time. Some databases have `FETCH FIRST k ROWS WITH TIES`, which does the reading for you; the order
by key and the final cut remain.

| Argument | Meaning |
|---|---|
| `score` | the number the source is ordered by, falling |
| `key` | what decides among equal scores; different for every row |
| `max_extra` | how many rows more than `k` may be kept; default 1000 |

## Benchmark

```bash
velopt bench indexing.boundary_ties --quick
```

Eight equal searches meet eight different orders among equal scores. The scores of all answers must
agree. `different_answers` shows how many different answers there were, and `rows_read` what the
certainty costs. The time is of little interest: a plain cut does the least work.

## Time complexity

O(k + t) rows read for t further rows in the tie, and O((k + t) log(k + t)) to sort them. Ordering
everything is O(n log n).

## Space complexity

O(k + t), at most `k + max_extra` rows.

## Trade-offs

- It is always more work than a plain cut. What it buys is the same answer each time.
- If the source can order by score and key, let it: then the cut is right without this.
- Very large groups of equal scores reach the limit. A finer score helps more than a higher limit.

## Limitations

- **`complete=False` means that the answer may differ next time.** Rows above the boundary score are
  certain also then.
- Equal means exactly equal. Scores that differ in their last bits are not ties; see
  `indexing.stable_scores`.
- An approximate index that leaves rows out does so before this function sees them.
- `ValueError` for NaN, for rising scores, for two rows with the same score and key, and for
  negative numbers. Exceptions of the source are passed on.
- The source is left where the reading stopped; close it if it needs closing. No state is kept.

## Tests

`tests/indexing/boundary_ties` compares with ordering everything for many random orders among equal
scores, and covers the limit exactly at its border, how many rows are read, NaN and rising scores,
infinite scores and keys that are not unique.
