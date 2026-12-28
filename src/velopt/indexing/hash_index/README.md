# Hash index over records

`indexing.hash_index`

## Problem

A list of records is asked again and again for "all with this key", and every question reads the
whole list. The work grows with the number of records times the number of questions, although each
answer is small.

## When to use it

- The same records are asked more than once or twice.
- The question is about equality: this customer, this status, this date.
- The keys can be hashed (strings, numbers, tuples of these).

## Approach

Read every record once and note its position under its key in a dictionary. A question then goes to
one entry of the dictionary and touches only the records it returns.

## Baseline implementation

[baseline.py](baseline.py) is a list comprehension that compares the key of every record.

## Optimized implementation

[optimized.py](optimized.py) keeps two dictionaries:

1. position to key and record, in the order of arrival,
2. key to its positions, in ascending order.

Because positions only grow, the records of a key come out in their original order without sorting.
Equal records keep their own positions and are all returned. `add` appends one position; `remove`
takes one out and drops the key when none is left. `find_any` takes several keys, ignores repeated
ones, and sorts the positions it found, so the answer has the order of the list.

## Usage

```python
from velopt.indexing import RecordIndex

orders = [("ada", 1), ("bob", 2), ("ada", 3)]
index = RecordIndex(orders, key=lambda order: order[0])

assert index.find("ada") == [("ada", 1), ("ada", 3)]
position = index.add(("bob", 4))
assert index.find_any(["bob", "eve"]) == [("bob", 2), ("bob", 4)]
index.remove(position)
```

## Benchmark

```bash
velopt bench indexing.hash_index --quick
```

Fifty lookups by scanning, by an index that is built for these lookups alone, and by an index that
already exists.

## Time complexity

Building: O(n). A lookup: O(m) for m results; `find_any`: O(m log m). `add`: O(1). `remove`: O(m)
for the m records that share the key, a move of small integers. A scan is O(n) for each lookup.

## Space complexity

O(n): a dictionary entry, a small tuple and a position for each record, and a list for each key.
The records themselves are not copied.

## Trade-offs

- For a single question a scan is cheaper than building the index.
- Every change to the records must go through `add` and `remove`.
- With a few distinct keys, most of the list is returned anyway and little is saved.
- It answers equality only. For ranges, keep a sorted list and use `bisect`.

## Limitations

- A key that cannot be hashed raises `UnhashableKey` (a `TypeError`), when a record is added and
  when it is asked for. A failed `add` leaves the index as it was.
- `remove` raises `KeyError` for a position that is empty or was removed.
- The key is read when the record is added. A later change to the record is not noticed.
- Dictionary equality applies: `1`, `1.0` and `True` are the same key. A NaN is found only by the
  same object.
- Safe for any number of reading threads while nobody writes; put a lock around writes.

## Tests

`tests/indexing/hash_index` compares the index with the scan on random records through random
additions and removals, and covers duplicates, empty input, several keys and unhashable keys.
