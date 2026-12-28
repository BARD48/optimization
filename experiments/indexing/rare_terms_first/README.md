# Rarest terms first (experiment)

`indexing.rare_terms_first`

## Problem

A ranked query scores every document that holds any of its words. The common words bring most of
these documents, and each of them counts little.

## When to use it

It is kept as an experiment and **not recommended**: it can lose results. Consider it only if

- missing some of the best documents does no harm, for example in a first stage whose results are
  ranked again and mixed with other sources, and
- you measure the loss on your own queries.

For exact results use `indexing.block_max_topk`, which also skips documents, but only those that
provably cannot be among the best.

## Approach

Go through the query's words from the rarest to the most common and collect the documents that hold
them. Stop when there are enough candidates. Score the candidates with all words of the query.

## Baseline implementation

[baseline.py](baseline.py) scores every document that holds any query word, sorts, and cuts.

## Optimized implementation

[optimized.py](optimized.py):

1. Sorts the query's words by the number of documents that hold them.
2. Adds the holders of each word to the candidates until `enough` are found.
3. Scores each candidate exactly, by looking up all query words.
4. Says in `complete` whether every word was used. Only then is the result certain to be exact.

## Usage

```python
from experiments.indexing.rare_terms_first import RareFirstIndex

index = RareFirstIndex([{"red": 0.2, "kiwi": 2.0}, {"red": 0.3}, {"red": 0.1, "fig": 1.0}])
found = index.search({"red": 1.0, "kiwi": 1.0}, k=1, enough=1)
assert found.hits == [(0, 2.2)] and not found.complete
```

Experiments are not part of the installed package. Run this from a checkout of the repository.

## Benchmark

```bash
velopt bench indexing.rare_terms_first --quick
```

The check of equality is weaker here than elsewhere, on purpose: returned documents must have their
exact scores and the right order, but documents may be missing. `recall` is the share of the true
best ten that were found. Read it before you look at the time.

## Time complexity

O(c × t) for c candidates and t query words, against O(p) for all p postings of the query's words.

## Space complexity

O(c) candidates, and an index with a dictionary per word, which is larger than lists of postings.

## Trade-offs

- **Why it is not recommended:** a document that holds several common words can beat one that holds
  the rarest word alone. It is lost, and nothing in the result says so, except that `complete` is
  false. How often this happens depends on the queries: those with one distinctive word suffer
  little, those of several ordinary words a lot.
- A higher `enough` loses less and saves less. When nearly everything becomes a candidate, looking
  up each word per document is slower than reading the postings in order.
- No fixed value of `enough` is right for every collection size.

## Limitations

- Results can be incomplete whenever `complete` is false.
- `ValueError` is raised for a negative `k` and if `enough` is smaller than `k`.
- Words that no document holds are ignored.
- The index does not change after it is built; threads may share it.

## Tests

`tests/experiments/indexing/rare_terms_first` checks that all returned scores and their order are
exact, that a result marked complete equals the full ranking, and that a known loss occurs.
