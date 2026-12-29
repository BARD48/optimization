# Strictest match first (experiment)

`indexing.strict_first_tiers`

## Problem

A search that accepts any word of the query matches a large part of the collection. Scoring all of
it is slow. Stopping after so many in the order of storage is quick and keeps arbitrary hits.

## When to use it

It is an **experiment**: it can lose results. Consider it only if

- a fixed limit on candidates is a must, because scoring one document is costly,
- a document with several words of the query is what the reader wants, more than one with a single
  unusual word, and
- you measure the loss on your own queries.

For exact results use `indexing.block_max_topk`. It also skips documents, but only those that
provably cannot be among the best.

## Approach

Collect candidates from the strictest match to the loosest: first the documents with all
informative words, then those with all but one, then smaller combinations, at last any word. Stop
when the budget of candidates is full. Rank only the candidates, with all words of the query.

## Baseline implementation

[baseline.py](baseline.py) scores every permitted document that holds any word of the query.

## Optimized implementation

[optimized.py](optimized.py), `StrictFirstIndex`:

1. A word is informative if few documents hold it. The rarest ones count, up to a limit.
2. Combinations of the same size are one level, those with the rarest words first. The number of
   combinations is bounded; a level that would pass the bound is left to the last tier.
3. The postings of a word are kept with the highest weight first. A tier that does not fit gives
   the documents in which its rarest word counts most, not the first ones stored.
4. What an earlier tier took is not taken again.
5. An access filter is asked inside every tier, so documents the caller may not see take no room.
6. `complete` says that every permitted document with a query word was a candidate. Only then is
   the result certain to be exact.

## Usage

```python
from experiments.indexing.strict_first_tiers import StrictFirstIndex

index = StrictFirstIndex([{"quartz": 6.0}, {"red": 1.0, "apple": 1.0}, {"red": 0.1}])
query = {"quartz": 1.0, "red": 1.0, "apple": 1.0}
found = index.search(query, k=1, budget=1, common_share=1.0)
assert found.hits == [(1, 2.0)] and not found.complete  # document 0 is better, and lost
```

Experiments are not part of the installed package. Run this from a checkout of the repository.

## Benchmark

```bash
velopt bench indexing.strict_first_tiers --quick
```

All documents, exact pruning by blocks, `rare_terms_first` and two budgets of the strict tiers
answer the same queries, with none, one or two rare words. Scores and order must be right;
documents may be missing. `recall` is the share of the true best ten that were found, for each
kind of query. Read it before the time.

On the generated data the queries of common words alone lose first, and a small budget loses more
than a large one. `rare_terms_first` scores more documents and loses more there, but needs less
time when a query has a rare word, because it does not walk lists in combinations. On small
collections collecting tiers costs more than scoring everything.

## Time complexity

Collecting reads at most the whole list of the driving word once for each combination, plus the
lists of the last tier: O((c + 1) x p) for c combinations and p postings, when the budget never
fills. Ranking is O(candidates x words of the query).

## Space complexity

A dictionary and an ordered list for each word, more than plain lists of postings. A search holds
the candidates and the documents it was refused.

## Trade-offs

- **It loses good results.** One rare word can weigh more than two common ones together, and its
  document is reached after theirs, perhaps not at all. A rare word is tried first among
  combinations of one size, not before a larger combination.
- It bounds the number of documents scored, not the reading. Combinations that match nothing are
  read in full.
- `rare_terms_first` prefers documents with unusual words, this one documents with many words.
  Which loses less depends on what the queries mean.
- Exact pruning needs no budget and loses nothing. Try it first.

## Limitations

- Results can be incomplete whenever `complete` is false, and nothing says which are missing.
- Which words are informative depends on `common_share`; no value suits every collection.
- Words that no document holds are ignored, so "all words" means all known words.
- `ValueError` for a negative `k`, a budget below `k`, `common_share` outside (0, 1],
  `max_informative` below 1 and a negative `max_combinations`.
- The index does not change after it is built; threads may share it.

## Tests

`tests/experiments/indexing/strict_first_tiers` checks on random data with a filter that returned
scores and order are exact, that the budget holds and that a result marked complete equals the
full ranking. It also covers the order of the tiers, the cut by weight, the bound on combinations
and a known loss.
