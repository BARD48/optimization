# Ordering answers by their index

`vectors.index_order`

## Problem

A service answers a batch in any order and numbers the items. The program sorts them by number and trusts the
result. If an item is missing or comes twice, everything behind it is assigned to the wrong input, and no
error is raised.

## When to use it

- Items carry their position, and the positions are supposed to be 0, 1, 2 and so on.
- A wrong assignment would be worse than an error.

## Approach

The index already says where an item belongs. Make a list of the right length and put each item at its
place. A place outside the list, or one that is taken, is a fault that shows at once.

## Baseline implementation

[baseline.py](baseline.py) checks the types, sorts by index, and compares the sorted indexes with 0, 1, 2 and
so on.

## Optimized implementation

[optimized.py](optimized.py) goes over the items once. For each it asks: is the index an integer, is it in
range, is the place free? With n items and n different places, none can be missing. The error names the item
and its index.

## Usage

```python
from velopt.vectors import order_by_index

answers = [{"index": 1, "text": "b"}, {"index": 0, "text": "a"}]
assert [answer["text"] for answer in order_by_index(answers, count=2)] == ["a", "b"]
assert order_by_index([(1, "y"), (0, "x")], index=lambda pair: pair[0]) == [(0, "x"), (1, "y")]

try:
    order_by_index([{"index": 0}, {"index": 0}])
except ValueError as error:
    print(error)  # item 1: the index 0 was there before
```

| Argument | Meaning |
|---|---|
| `index` | a function that gets the index of an item; default: `item["index"]` |
| `count` | the number of items expected |

Run the example with `velopt demo vectors.index_order`.

## Benchmark

```bash
velopt bench vectors.index_order --quick
```

Both variants check the same things and must return the same list. The data sets cover many items in random
order, a few items, and items that are in order already.

## Time complexity

O(n), against O(n log n) for sorting. Sorting a list that is in order already is O(n) as well.

## Space complexity

One list of n places.

## Trade-offs

- **The gain in time is modest.** Python's sort is written in C, and the placement is a Python loop, so for a
  few dozen items there is no difference worth having. Use this for its checks and its error messages.
- An unchecked `sorted(items, key=...)` is shorter and quick. It is also how items get mixed up unnoticed.
- If the indexes have gaps on purpose, a dictionary by index is the right structure.

## Limitations

- The indexes start at 0. For items numbered from 1, pass an `index` function that subtracts one.
- All faults raise `ValueError`; errors of the `index` function, such as `KeyError`, pass through.
- Give `count` if you know it: the last items of a batch could be missing without a gap.
- The input is not changed. Pure, safe in threads, and it does not wait.

## Tests

`tests/vectors/index_order` tries all orders of a few items, compares random batches and faults with the
baseline, and covers missing, repeated, negative, too large, boolean and non-integer indexes.
