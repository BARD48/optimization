# Top k with block maxima

`indexing.block_max_topk`

## Problem

Ranked search adds up a score for every document that holds any word of the query, sorts them all,
and then shows ten. A common word alone brings thousands of documents that never had a chance.

## When to use it

- A ranked query wants few results from many matching documents.
- The score is a sum of non-negative weights per term, as in BM25, tf-idf or learned sparse models.
- The index is read far more often than it is built.

## Approach

Cut the document numbers into blocks. For each term, store the largest weight it has in each block.
The sum of those maxima bounds every score in the block. Open the most promising blocks first; as
soon as the next bound is below the k-th best score, no later block can change the result.

This is the idea behind WAND, MaxScore and block-max indexes, in a form that suits Python: the
decision is made for a block of documents and not for each document.

## Baseline implementation

[baseline.py](baseline.py) is an inverted index that scores every matching document and sorts.

## Optimized implementation

[optimized.py](optimized.py):

1. Adds the block maxima, times the query weights, to a bound for each block.
2. Visits the blocks from the highest bound down and scores the documents inside exactly.
3. Keeps the best k in a heap whose worst entry is on top.
4. Stops when a bound is below that worst entry. With an equal bound it goes on, because the block
   may hold an equal score with a lower document number.

Scores and bounds are added in the same order of terms. Floating-point addition never turns
"smaller or equal" around when both sides are rounded the same way, so a bound is safe without a
margin.

## Usage

```python
from velopt.indexing import BlockMaxIndex

documents = [{"red": 1.0, "apple": 2.0}, {"red": 1.5}, {"pear": 3.0, "red": 0.5}]
index = BlockMaxIndex(documents)
found = index.search({"red": 1.0, "pear": 0.5}, k=2)
assert found.hits == [(2, 2.0), (1, 1.5)]
assert found.scored <= 3
```

Compute the weights once, when you build the index. Raise a query weight to make a word count more.

## Benchmark

```bash
velopt bench indexing.block_max_topk --quick
```

Three-word queries over a made-up corpus with word frequencies like those of real text. Compared
are hits, scores and order; the number of scored documents is shown.

## Time complexity

For B blocks touched by the query's terms: O(B log B) for the bounds, plus the postings of the
opened blocks. In the worst case all blocks are opened, and the bounds are extra work.

## Space complexity

The postings, plus one maximum and two small lists for each pair of term and block. Smaller blocks
prune better and cost more memory. The search holds the scores of one block and k hits; the baseline
holds the scores of all matches.

## Trade-offs

- With few matching documents, or with k close to their number, nothing can be skipped.
- If all weights of a term are alike, every bound is alike, and little is skipped.
- Pruning is best when similar documents have neighbouring numbers. Number them by topic, source or
  date before building the index.
- A search engine or database with this built in is the better choice for large collections.

## Limitations

- The index is built once; there is no update. Build a new one and swap it in.
- `ValueError` is raised for negative, infinite or NaN weights, a negative `k` and a block size
  below one.
- Documents that hold none of the query's terms are not found, whatever `k` is.
- Bonuses that are not part of the sum (recency, phrases) are not covered by the bounds.
- Searches change nothing and may run in several threads.

## Tests

`tests/indexing/block_max_topk` compares hits and order with brute force on random corpora with many
equal scores, for several block sizes and all k, checks the bounds, and shows that blocks are
skipped where that is possible.
