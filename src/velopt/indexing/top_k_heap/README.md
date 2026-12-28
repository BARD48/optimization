# Top k with a heap

`indexing.top_k_heap`

## Problem

"The best twenty" is written as `sorted(rows)[:20]`. That puts every row in order, and first of all
holds every row in memory, only to throw nearly all of them away.

## When to use it

- k is small compared with the number of items.
- The items come from a stream (a cursor, a file, a generator) and need not be kept.

## Approach

Keep the best k items seen so far in a heap with the worst of them on top. A new item is compared
with that one; most are rejected by this single comparison and are never stored.

## Baseline implementation

[baseline.py](baseline.py) is `sorted(items)[:k]`.

## Optimized implementation

[optimized.py](optimized.py):

1. Puts the first k items into a heap. Each entry knows the item's number, so that among equal
   items the latest one is the worst.
2. Compares every further item with the worst entry only. If it is better, it takes that place.
3. Sorts the k entries at the end.

If the number of items is known and k is more than a small part of it, sorting is quicker, and is
used. `heapq.nsmallest` and `nlargest` work in a similar way. They compare with `==` as well as with
`<`, though, and lose the order of equal items if a class defines only `<`. This version needs only
`<`, as `sorted` does, and has the same arguments as `sorted`.

## Usage

```python
from velopt.indexing import top_k

scores = {"ann": 3, "bob": 9, "cem": 9, "dia": 1}
assert top_k(scores, 2, key=scores.get, reverse=True) == ["bob", "cem"]
assert top_k(iter([5, 1, 4]), 1) == [1]
```

## Benchmark

```bash
velopt bench indexing.top_k_heap --quick
```

The best twenty of a stream of rows with many equal scores. Compare time and the peak of Python's
memory.

## Time complexity

O(n + r log k), where r is the number of items that enter the heap. For items in random order r is
about k × log(n / k); in the worst case, when every item is better than all before, it is n. Sorting
is O(n log n).

## Space complexity

O(k) for a stream; sorting it would hold all n. When a full sort is chosen, the items were already
in a collection, and the copy holds only references.

## Trade-offs

- `sorted` runs in C and is very quick on data that is already partly ordered. The heap's loop and
  comparisons run in Python: for large k, or when the best items come last, sorting is quicker,
  and the heap only saves memory.
- If the whole order is needed later (paging through all results), sort once.
- In a database, `ORDER BY ... LIMIT k` does the same before the rows are sent.

## Limitations

- `ValueError` is raised for a negative k. (A slice with a negative end means something else.)
- Items, or their keys, must be comparable with each other; a `TypeError` is passed on. NaN has no
  place in any order and gives an undefined result, as with `sorted`.
- A stream is consumed to its end, unless k is 0.
- There is no state; threads may call it, each with its own iterator.

## Tests

`tests/indexing/top_k_heap` compares with `sorted` for all k from 0 to more than n, with key and
reverse, many ties and items that define only `<`, and counts how many items of a stream are alive
at the same time.
