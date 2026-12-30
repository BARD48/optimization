# Packed pairs

`memory.packed_pairs`

## Problem

An index often holds pairs of an id and a small number: document and count, user and role, row and
page. As a list of tuples each pair costs a reference, a tuple object and up to two integer
objects, many times the few bytes of information in it.

## When to use it

- Large numbers of (id, small number) pairs, read by id.
- Both numbers are whole, not negative, and together fit in 64 bits.
- The pairs change seldom, and rebuilding is fine.

## Approach

Put the id in the high bits and the small number in the low bits of one 64 bit integer, and keep
the integers in an `array`. The integers sort exactly as the pairs do, so binary search on the
array finds a pair or all pairs of an id.

## Baseline implementation

[baseline.py](baseline.py) is a sorted list of tuples with the same lookup through `bisect`.

## Optimized implementation

[optimized.py](optimized.py), `PackedPostings`:

1. Checks both numbers of every pair against their room. A pair that does not fit raises
   `ValueError` with its position; nothing is cut off silently.
2. Packs them, and sorts only if the input was not in order already.
3. Offers `len`, iteration, indexing and slices that give tuples, `in`, and `fields(id)`.

## Usage

```python
from velopt.memory import PackedPostings

postings = PackedPostings([(42, 3), (7, 1), (42, 9)], field_bits=16)
print(postings.fields(42))  # [3, 9]
print(list(postings))  # [(7, 1), (42, 3), (42, 9)]
print((7, 1) in postings, len(postings))
```

`field_bits` is the room for the second number (default 16: up to 65535). The id gets the rest.

Run the example with `velopt demo memory.packed_pairs`.

## Benchmark

```bash
velopt bench memory.packed_pairs --quick
```

Two columns of numbers become sorted postings, and a share of the ids is looked up. `held_bytes`
is the memory the postings keep; it is the point of the comparison.

## Time complexity

Building is O(n), or O(n log n) for unsorted input. `fields` and `in` are O(log n) plus the pairs
found.

## Space complexity

Eight bytes a pair, plus the array's spare room. Sorting unsorted input needs a temporary list of
all the integers.

## Trade-offs

- Building checks and packs every pair in Python. For small lists that takes about as long as
  sorting the tuples, so only the memory is gained.
- Reading makes new tuples and integers. Code that walks over all pairs again and again is quicker
  with the objects.
- With NumPy at hand, a sorted `uint64` array and `searchsorted` answer many lookups in one call.

## Limitations

- Read-only. To add pairs, build again, or keep the new ones apart until the next build.
- Negative numbers and numbers outside their room raise `ValueError` at build.
- `fields` of an id that cannot exist returns an empty list; it is no error.
- Reading from several threads is safe.

## Tests

`tests/memory/packed_pairs` compares random pairs with the list of tuples, and covers duplicates,
order, both ends of the ranges, refused numbers, slices and lookups of absent ids.
