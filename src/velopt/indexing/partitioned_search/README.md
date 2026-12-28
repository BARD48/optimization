# Search with a visibility filter

`indexing.partitioned_search`

## Problem

Most items of a search are for everybody and a few only for certain people. One index over
everything must rank items the caller may not see and filter them out afterwards. The filter breaks
"best ten and stop", and if hidden items count in the word statistics, the scores of visible items
give them away.

## When to use it

- Results are ranked, and visibility differs between callers.
- Restricted items are a small part, and each caller may see only a few of them.
- It must not be possible to infer hidden items from visible results.

## Approach

Divide the items into two parts. The large common part needs no filter, so any index will do. The
restricted items are compared one by one, and only those the caller may see. Both parts use the same
score and the same order, so the two results can be merged into the exact answer. Statistics come
from the common part alone.

## Baseline implementation

[baseline.py](baseline.py) ranks all matching items in one index, sorts them, and walks down the
ranking until it has found enough visible ones.

## Optimized implementation

[optimized.py](optimized.py):

1. `put` places an item in the inverted index or, if it has readers, among the restricted ones. A
   change of readers moves it, and it is never in both parts.
2. `search` weighs each query word by its rarity among the common items.
3. It adds up scores along the postings of the common part, then scores the restricted items the
   caller may read. The words are added in the same order, so the numbers are the same to the last
   digit wherever an item is kept.
4. The best k of both are chosen by score and then by identity.

The scoring is a small stand-in. Use your own, as long as both parts compute the same.

## Usage

```python
from velopt.indexing import PartitionedIndex

index = PartitionedIndex()
index.put(1, ["travel", "plan"])
index.put(2, ["travel", "budget"], readers=["ann"])

assert [number for number, score in index.search(["travel"], 10, "ann").hits] == [1, 2]
assert [number for number, score in index.search(["travel"], 10, "bob").hits] == [1]
```

## Benchmark

```bash
velopt bench indexing.partitioned_search --quick
```

Searches by members of twenty teams, with one item in thirty restricted to one member. Hits, scores
and order must be equal.

## Time complexity

O(p + r) for a search: p postings of the query words in the common part and r restricted items, each
of which is checked for the caller. The choice of the best k adds O(m log k) at most for m matches.
Ranking everything adds a sort of all matches.

## Space complexity

O(total number of words) in both; the restricted part has no postings.

## Trade-offs

- The restricted part is read for every search. When it is no longer small, index it as well, by
  reader.
- With no restricted items a single index is simpler and does the same.
- In this in-memory form the common part is still scored completely. The gain is larger with an
  index that stops early, such as `indexing.block_max_topk` or an approximate vector index, because
  such an index does not get along with filters at all.

## Limitations

- The caller's name is taken as given. Check who is asking before you call `search`.
- Words that occur only in restricted items count as unknown words: they weigh the most.
- Scores do not depend on hidden items, but response times can. If that matters, measure it.
- `readers=None` means everybody, an empty collection means nobody. A single string raises
  `TypeError`, because it would be read as a collection of letters.
- `ValueError` is raised for a negative k. An item without any query word is not a hit.
- Not safe for concurrent use: put a lock around it.

## Tests

`tests/indexing/partitioned_search` compares random collections, callers and moves between the parts
with the filtered full ranking, and checks that hidden items change nothing a caller can see.
