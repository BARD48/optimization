# Pairs among changing items

`indexing.incremental_pairing`

## Problem

A program keeps a list of matching pairs: duplicates, related documents, conflicts. Every new item
is compared with all others, so the work for each arrival grows with the collection, and finding the
pairs again after a change costs the full square.

## When to use it

- Items arrive, change and disappear one at a time, and the pairs must stay current.
- Items that match have something in common that can be named: a word, a number, an address.
- Most items have nothing in common with each other.

## Approach

Let a function extract keys from an item, such that two matching items share at least one. An index
from key to items then answers "who could match this?", and only those are compared. Each item
remembers its partners, so a change or a removal retracts exactly the pairs that are gone.

## Baseline implementation

[baseline.py](baseline.py) compares each new or changed item with every other item.

## Optimized implementation

[optimized.py](optimized.py):

1. `put` computes the keys, collects the items that share one, and compares each of them once.
2. It compares the partners found with those from before: the difference is the answer,
   `added` and `retracted`.
3. `remove` retracts the item's pairs and drops its keys.
4. `full_pass` compares the items that share no key. It finds what incomplete keys miss, keeps
   these pairs, and is meant for a quiet hour or for testing your keys.

## Usage

```python
from velopt.indexing import PairKeeper

keeper = PairKeeper(keys=str.split, matches=lambda a, b: len({*a.split()} & {*b.split()}) >= 2)
keeper.put(1, "red apple pie")
change = keeper.put(2, "apple pie recipe")
assert change.added == {(1, 2)}
assert keeper.put(2, "plum cake").retracted == {(1, 2)}
assert keeper.full_pass() == set()  # the keys missed nothing
```

## Benchmark

```bash
velopt bench indexing.incremental_pairing --quick
```

Titles arrive one by one and match when they share three words. Compared are the comparison with
all others, single words as keys, and pairs of words as keys. All must find the same pairs; the
number of comparisons is shown.

## Time complexity

`put`: O(k + c) for k keys and c items that share one of them, plus c comparisons. `remove`: O(k +
p) for p partners. `full_pass`: O(n²).

## Space complexity

O(n × k) for the index and O(pairs). Items are kept, not copied.

## Trade-offs

- Everything depends on the keys. A key that many items share ("the") leads to many comparisons;
  longer keys, such as pairs of words, are more selective but there are more of them.
- With a few dozen items, comparing with all is as quick.
- To find all pairs once in a fixed list, sort or group by key; nothing has to be maintained.

## Limitations

- **The keys must be complete**: two matching items share at least one. Otherwise pairs are missed,
  until `full_pass` finds them. A pair found that way is lost again when one of its items is
  replaced, unless the new version shares a key with the other.
- `matches` must be symmetric and must depend on nothing but the two items.
- If `keys` or `matches` raises, the keeper stays as it was. `remove` raises `KeyError` for an
  unknown identity.
- An item that is changed in place is not noticed; call `put` again.
- Not safe for concurrent use: put a lock around it.

## Tests

`tests/indexing/incremental_pairing` compares random series of additions, changes and removals
with the pairs of a full comparison, applies the reported changes to a copy, and covers weak keys,
errors in both functions and the clean-up of the index.
