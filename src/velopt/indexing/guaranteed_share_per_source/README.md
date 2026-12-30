# Guaranteed share per source

`indexing.guaranteed_share_per_source`

## Problem

Several ranked candidate lists are merged by weight into a short pool. The best item of a light
source scores below everything the heavy sources offer, so it never enters: that source costs time
on every query and adds nothing.

## When to use it

- Hybrid retrieval or any merge of ranked lists with unequal weights and a small pool.
- A later stage (a re-ranker, a model) can judge the admitted items.

`indexing.top_k_heap` picks the best of one scored set; this technique decides who may compete.

## Approach

Admit the first `floor` entries of every source, fill the rest of the pool by weight.

## Baseline implementation

[baseline.py](baseline.py), `weighted_merge`: reciprocal ranks times weight, best claim per item,
cut at the size.

## Optimized implementation

[optimized.py](optimized.py): `merge_with_floor`, and `reachable_sources`, which says for given
weights, list lengths and pool size which sources can reach the pool at all.

## Usage

```python
from velopt.indexing import merge_with_floor, reachable_sources

weights = {"text": 1.0, "tags": 0.1}
print(reachable_sources({"text": 50, "tags": 50}, weights=weights, size=10, floor=0))
pool = merge_with_floor({"text": [1, 2, 3], "tags": [9]}, weights=weights, size=3)
print([claim.item for claim in pool])
```

Run the example with `velopt demo indexing.guaranteed_share_per_source`.

## Benchmark

```bash
velopt bench indexing.guaranteed_share_per_source --quick
```

Three sources, one of them light; each query's answer is the first hit of one of them. The floored
merge must keep every answer the plain one had. Look at `answers_in_pool`. The made-up data is
chosen to show the effect; how often it happens with your sources has to be measured.

## Time complexity

O(n log n) for n entries in all lists.

## Space complexity

O(n).

## Trade-offs

- A certain place is taken from the next best item by weight. If a source is mostly noise, that is
  a loss: give it a floor only if its top hits are worth judging, or drop it.
- It is no faster than the plain merge.

## Limitations

- The same floor for every source. Order in the pool is by score, so a floored entry is last
  unless a later stage reorders.
- `ValueError` when the floors do not fit into the pool or a weight is missing, negative or not
  finite. Pure functions.

## Tests

`tests/indexing/guaranteed_share_per_source` compares floor 0 with the plain merge on seeded
lists and covers floors, duplicates, ties, refused configurations and reachability.
