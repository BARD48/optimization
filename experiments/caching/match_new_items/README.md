# Matching new items with cached rankings

`caching.match_new_items`

An experiment: it is right for one kind of score only, and must not be the only check for others.

## Problem

The best ten items for a query are cached. A new item may belong among them, but no dependency tells
so: when the ranking was made, the item did not exist. The safe answer is to drop all rankings at
every new item, and with frequent additions the cache is then empty most of the time.

## When to use it

- The score of an item depends on the query and on this item alone: a sum of its own weights, a
  distance between two fixed vectors, a date.
- Additions are frequent, and searching costs much more than scoring one item against all cached
  queries.

## Approach

A new item changes a ranking only by entering it. So score it against each cached query and compare
with the last place. Drop the rankings it can enter, and keep the others.

## Baseline implementation

[baseline.py](baseline.py) drops every ranking at every change.

## Optimized implementation

[optimized.py](optimized.py):

1. A ranking is stored with its scores and the set of its items.
2. `added` scores the new item against each cached query. It can enter if the ranking has a free
   place, if its score is above the last one, or if it is equal and its number is lower.
3. `removed` drops the rankings that contain the item.
4. If anything was added or removed while a search was running, its result is not stored, because it
   is not known whether the search has seen the change.

## Usage

```python
from experiments.caching.match_new_items import RankingCache

prices = {1: 30, 2: 20}


def score(limit, price):
    return -price if price <= limit else None  # the cheapest first


def search(limit):
    found = [(n, -price) for n, price in prices.items() if price <= limit]
    return sorted(found, key=lambda hit: (-hit[1], hit[0]))[:1]


cache = RankingCache(score, k=1)
assert cache.get(50, search) == [(2, -20)]
prices[3] = 25
assert cache.added(3, 25) == []  # not cheap enough for the first place
prices[4] = 10
assert cache.added(4, 10) == [50]
assert cache.get(50, search) == [(4, -10)]
```

## Benchmark

```bash
velopt bench caching.match_new_items --quick
```

Repeated queries over a collection in which one step of ten adds an item. The score depends on the
query and the item alone, and every ranking must be the right one. `searches` counts what was
computed.

## Time complexity

O(q) scores for a new item and q cached queries, instead of up to q searches afterwards. A removal
looks at q sets.

## Space complexity

O(q × k), with a set of k numbers for each ranking beside the hits.

## Trade-offs

- **Why it is not recommended as the only check:** many scores depend on the whole collection. If
  rare words count more, as in common text search, one more item with a word makes that word less
  rare and moves items that were there before. The new item does not enter, the ranking is wrong,
  and nothing shows it. The same holds for normalised scores, for approximate indexes, and for a
  final stage that compares the candidates with each other. A test shows such a case.
- For those scores, use it only to drop rankings early, together with a maximum age or a version of
  the collection.
- With many cached queries and a costly score, matching costs as much as the searches it saves.
- If items arrive in groups, one drop for the group is simple and may be enough.

## Limitations

- `score` must be the very function that makes the rankings, with the same rounding.
- Equal scores must be ordered by rising identity, in the search as well.
- A change that is not reported is never noticed. Report it after it is visible to the search.
- `added` holds the lock while it scores, so other callers wait for that time.
- `ValueError` for `k` or `max_queries` below 1. An exception of `score` is passed on and leaves the
  rankings as they are; drop them if you go on.
- Thread-safe.

## Tests

`tests/experiments/caching/match_new_items` proves on random additions and removals that no ranking
is missed with an independent score, and that some are with a score that depends on the collection.
It covers ties at the last place, short rankings, changes during a search, and the bound.
