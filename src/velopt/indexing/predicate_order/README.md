# Order of conditions

`indexing.predicate_order`

## Problem

A filter joins several conditions with "and" and asks them in the order somebody wrote them. When a
slow pattern search stands before a simple comparison that rejects nearly everything, the slow test
runs for every item.

## When to use it

- Several independent conditions must all hold.
- Their costs or their rejection rates are very different, or change with the data.
- The conditions come from configuration or from users, so nobody can order them by hand.

## Approach

A condition costs time and saves the later conditions for the items it rejects. For independent
conditions the best order is by cost divided by rejection rate, lowest first. Measure both on a
sample of the real items.

## Baseline implementation

[baseline.py](baseline.py) uses `all(...)` over the conditions as given.

## Optimized implementation

[optimized.py](optimized.py) offers two forms:

- `cheapest_first(predicates, sample)` measures every condition once on a sample and returns them in
  a good order.
- `PredicateChain(predicates)` is itself a condition. It measures on the first items and then on one
  item in `sample_every`, and reorders when the figures say so. Old measurements lose half of their
  weight from time to time, so the order can follow the data.

Conditions of equal worth keep the order you gave them. Those that never reject anything go last.

## Usage

```python
from velopt.indexing import PredicateChain, cheapest_first

words = ["apple", "fig", "banana", "kiwi"] * 50
conditions = [lambda word: "gif" in word[::-1], lambda word: len(word) == 3]
chain = PredicateChain(conditions)
assert [word for word in words if chain(word)] == ["fig"] * 50

fixed = cheapest_first(conditions, sample=words[:20])
assert all(condition("fig") for condition in fixed)
```

## Benchmark

```bash
velopt bench indexing.predicate_order --quick
```

Records are filtered by a pattern search in a long text, a flag and an equality, written in this
order. The accepted records must be the same; the number of pattern searches is shown.

## Time complexity

The same worst case as before: every condition for every item. In a good order, the expected cost of
an item is the first condition, plus each later one times the share of items that get there. The
chain adds a full evaluation for one item in `sample_every`.

## Space complexity

A few numbers per condition.

## Trade-offs

- If the order is obvious and never changes, write it down by hand and use a plain `and`.
- With conditions that are all cheap, the chain's own call costs more than it saves.
- The rule assumes independent conditions. If one condition rejects the same items as another, the
  chosen order can be a little worse than the best one, but never wrong.

## Limitations

- **Conditions must have no side effects and must accept every item**, in any order. A condition
  that is protected by an earlier one ("is not None" before "has a name") must be merged with it.
- An exception from a condition is passed on. Which condition is asked first may change, so an
  item that makes a condition fail may pass unnoticed when another one rejects it before.
- `ValueError` is raised if `sample_every` is below one. No conditions at all accept everything.
- Use one chain per thread. Answers stay right if threads share one, but measurements blur.
- Time comes from a monotonic clock, which you can replace with `clock=`.

## Tests

`tests/indexing/predicate_order` compares answers with the plain filter on random conditions, and
uses a clock of its own to check the order, the adaptation to changed data and the number of
expensive calls.
