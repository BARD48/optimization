# An index for each size of partition

`indexing.tiered_index`

An experiment: it works, but it is seldom worth its parts.

## Problem

Data is split into partitions, for example by customer. Most of them are tiny and a few are huge,
and all of them use the same kind of index. That is too much for the tiny ones, and in the huge
ones each insertion into one sorted list moves a large part of it.

## When to use it

- The sizes differ by many orders of magnitude, and the huge partitions change all the time.
- You have measured that insertions into the huge ones are what takes the time.

## Approach

Choose the structure by the size of the partition: look through a tiny one, keep a middle one as
one sorted list, cut a huge one into chunks. Change the structure when the size has clearly passed
a border, and change back only much further down.

## Baseline implementation

[baseline.py](baseline.py) gives every partition one sorted list.

## Optimized implementation

[optimized.py](optimized.py):

1. Three small classes with the same four operations: an unordered list, a sorted list, and a list
   of sorted chunks that are split when they grow too long.
2. `TieredIndex` counts the entries of each partition. Above `small` and above `large` it moves the
   entries to the next structure.
3. The way back begins at half of these sizes, so adding and removing one entry around a border
   does not move everything each time.
4. A move builds the new structure first and then replaces the old one, all under the lock.

## Usage

```python
from experiments.indexing.tiered_index import TieredIndex

index = TieredIndex(small=2, large=1000)
for number, price in enumerate([30, 10, 20]):
    index.add("shop", price, f"item {number}")
assert index.between("shop", 10, 30) == [(10, "item 1"), (20, "item 2")]
assert index.tier("shop") == "sorted"
```

| Argument | Meaning |
|---|---|
| `small` | up to this size, entries are looked through; default 32 |
| `large` | above this size, the sorted list is cut into chunks; default 8192 |

## Benchmark

```bash
velopt bench indexing.tiered_index --quick
```

A mix of additions, removals and range queries, most of them on one partition. The answer of every
operation is compared.

## Time complexity

For a partition of n entries and an answer of r: O(n) for a tiny one, O(log n + r) to ask and O(n)
moved list slots to insert for a middle one, O(log n + r) to ask and at most one chunk plus the
list of chunks to insert for a huge one. A move costs O(n), after at least n / 2 changes.

## Space complexity

O(n). While a partition moves, its entries are referred to twice.

## Trade-offs

- **Why it is not recommended:** inserting into a sorted list moves memory in one block, which is
  quick up to surprisingly long lists. Three structures, two borders and the moves between them are
  a lot to test and to explain, and they pay only if the distribution is very uneven and the huge
  partitions are written to all the time.
- For partitions of similar or moderate size, one sorted list each is simpler and no slower.
- If only the huge partitions hurt, chunks for every partition are the simpler answer.
- Databases offer the same choice with partial indexes and partitions, without code of your own.

## Limitations

- The keys of a partition must be comparable with each other, and so must the identities of entries
  with equal keys.
- A move holds the lock, so other callers wait for it. How long depends on the size of the
  partition.
- `ValueError` unless 1 <= `small` < `large`. A key that cannot be compared raises `TypeError` in
  the operation that meets it.
- Safe for several threads, one operation at a time.

## Tests

`tests/experiments/indexing/tiered_index` runs random operations against a plain sorted list with
very low borders, checks both ways across each border, the distance between the way up and the way
down, splitting and emptying of chunks, and readers in other threads while partitions move.
