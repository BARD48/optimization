# Probe or scan by selectivity

`indexing.selectivity_choice`

## Problem

"The newest twenty items with this label." Through an index of labels, all holders of the label must
be collected and ordered: slow for a label that nearly every item has. Walking back from the newest
item is quick for that label, but reads everything for one that hardly any item has. A program that
always takes the same way is slow for one kind of question.

## When to use it

- The answer is the first few items of an order, restricted by a term.
- Terms are very unevenly spread, as words, labels and customers are.
- The order changes often (recency, priority), so that index entries cannot be kept sorted.

## Approach

The size of the index entry says how common the term is, before any item is read. A probe looks at
all holders. A walk finds a holder every 1 / share steps, so it needs about limit / share steps.
Compare the two estimates and take the cheaper way. This is what a database's planner does.

## Baseline implementation

[baseline.py](baseline.py) has the two fixed ways, `ProbedLookup` and `ScannedLookup`.

## Optimized implementation

[optimized.py](optimized.py):

1. Keeps the items in a dictionary in order of recency. `touch` takes one out and puts it in again;
   no index entry changes.
2. Keeps a set of holders for each term.
3. `newest` estimates both ways from the number of holders. A probe picks the newest holders with a
   small heap; a walk stops at the last holder it needs.
4. The result names the way taken and the share, so you can see and test the choice. With `path=`
   you can force a way.

## Usage

```python
from velopt.indexing import AdaptiveLookup

lookup = AdaptiveLookup((number, ["even" if number % 2 == 0 else "odd"]) for number in range(1000))
lookup.put("special", ["odd", "rare"])

assert lookup.newest("odd", 2).items == ["special", 999]
assert lookup.newest("odd", 2).path == "scan"
assert lookup.newest("rare", 2).path == "probe"
```

## Benchmark

```bash
velopt bench indexing.selectivity_choice --quick
```

Ten terms, from one in most items to one that occurs once: always by probe, always by scan, and
chosen. The items must be equal; the number of scans is shown.

## Time complexity

For n items, h holders and a limit k: a probe is O(h log k) at most, a walk about O(k × n / h). The
choice is O(1). `put`: O(number of terms), `touch`: O(1).

## Space complexity

O(n + total number of terms). The two ways need the items in order and the index at the same time.

## Trade-offs

- The estimate assumes that holders are spread evenly over the order. If a common term occurs only
  in the oldest items, the walk is chosen and reads far. The answer is still right.
- `PROBE_COST` weighs a look through the index against a step of the walk. The right number depends
  on your items; measure if the two are close.
- If the order never changes, keep each index entry sorted, and a probe can stop early as well.
- If only rare terms are asked for, the index alone will do.

## Limitations

- `ValueError` is raised for a negative limit or an unknown `path`; `KeyError` when an item that is
  not there is touched or removed.
- An unknown term gives an empty result with a share of 0.
- Terms are read when the item is put. Call `put` again if they change.
- Not safe for concurrent use: put a lock around it.

## Tests

`tests/indexing/selectivity_choice` compares both ways with a plain list through random changes, and
checks which way is chosen and that a walk stops as soon as it can.
