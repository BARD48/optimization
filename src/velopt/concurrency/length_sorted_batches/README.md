# Length-sorted batches

`concurrency.length_sorted_batches`

## Problem

Items are worked on in batches, and a batch is a rectangle: every item is filled up to the length
of the longest one. That is how models, matrix libraries and fixed-width formats want it. Real
lengths differ widely. If the batches are filled in the order of arrival, nearly each of them gets
one long item, and most of the work is done on padding.

## When to use it

- The cost of a batch depends on its longest item times the number of items.
- The lengths differ a lot.
- Many items are there at once, or may be read ahead.

## Approach

Sort by length, cut the sorted list into batches, and put the results back into the original order.
Do it window by window, so that a stream works too.

## Baseline implementation

[baseline.py](baseline.py) fills each batch in the order of arrival, with the same budget.

## Optimized implementation

[optimized.py](optimized.py):

1. Read `window` items ahead and sort them by size. The sort is stable.
2. Add items to a batch as long as the padded size, longest times number, stays within `budget`.
   Since the sizes rise, the next item is always the longest.
3. An item that is larger than the budget goes alone. It does not make others pay for it.
4. `map_by_length` gives each batch to your function and yields the results in the order of the
   items. A result waits only for those before it, never for more than one window.

## Usage

```python
from velopt.concurrency import batches_by_length, map_by_length


def model(batch):  # stands for something that works on a rectangle
    width = max(map(len, batch))
    rows = [text.ljust(width) for text in batch]
    return [len(row.split()) for row in rows]


texts = ["one", "a much longer text than the others", "two words", "x"]
print(list(map_by_length(model, texts, budget=40)))

for batch in batches_by_length(texts, budget=40):
    print(batch.indexes, batch.cells)
```

Pass `size` if the length is not `len(item)`, for example a number of tokens.

## Benchmark

```bash
velopt bench concurrency.length_sorted_batches --quick
```

A computation whose time grows with the padded cells, on texts of very different length. All
variants give the same results in the same order. `padded_cells` is the size of all rectangles
together.

## Time complexity

O(n log `window`) comparisons, and one call of `size` for each item. The computation itself is what
gets smaller.

## Space complexity

O(`window`) items and results.

## Trade-offs

- If all items have about the same length, sorting only costs time.
- The first result of a stream comes later, because a window is read ahead. A small window helps
  against that and sorts less well.
- If your function depends on which items share a batch, the results may differ.
- If the cost does not depend on the longest item, as with a server that packs items itself, the
  order does not matter.

## Limitations

- The budget limits the padded size only. To limit the number of items as well, choose `window`
  accordingly.
- A single item above the budget is passed on, not refused.
- An error of `compute` ends the generator. Results that were yielded before remain valid.
- `ValueError` for a `budget` or `window` below 1, a negative size, or if `compute` returns another
  number of results than it got items.
- The generators have no locks: each belongs to one consumer.

## Tests

`tests/concurrency/length_sorted_batches` checks on random lengths that each item comes exactly
once, that the budget and the window hold, that results are in order, how far a stream is read
ahead, items that are empty or too large, and that mixed lengths need fewer cells than in the order
of arrival.
