# Compute only the missing items of a batch

`caching.batch_reuse`

## Problem

An expensive function takes a batch: texts for a model, addresses for a geocoder, rows for a price
service. A document is processed again after a small edit, and the whole batch is sent again,
although almost all of it was computed before. Repeated items inside one batch are paid for as
well.

## When to use it

- Items are independent: the result of one does not depend on the others in the batch.
- Batches overlap with earlier ones, or contain duplicates.
- A call costs per item, in time or in money.

## Approach

Give every item a key made from its content. Look all keys up, send the different unknown items to
the function in one call, and put known and new results back into the order of the input.

## Baseline implementation

[baseline.py](baseline.py) passes the whole batch to the function.

## Optimized implementation

[optimized.py](optimized.py):

1. Each key is looked up once. Items with the same key are computed once, however often they
   occur.
2. The function is called at most once per batch, with the missing items in the order of the
   input.
3. The number of results must match the number of items, otherwise a `ValueError` is raised: a
   shifted list would give items the results of their neighbours, and the store would keep them.
4. Results are stored only after the whole call succeeded and was checked.
5. Results that were found are kept for the answer, so a bounded store may drop entries in
   between.

## Usage

```python
import hashlib
from velopt.caching import compute_missing

store = {}  # or any object with get(key, default) and store[key] = value


def model(texts):
    return [text.upper() for text in texts]


def key(text):
    return "model-1", hashlib.sha256(text.encode()).digest()


assert compute_missing(["a", "b", "a"], model, store=store, key=key) == ["A", "B", "A"]
assert compute_missing(["c", "a"], model, store=store, key=key) == ["C", "A"]  # only "c" is sent
```

The key names the model too: a new model must not get the results of the old one.

For a store with limits, give a cache the item assignment that `compute_missing` uses:

```python
from velopt.caching import TTLCache, compute_missing


class BoundedStore(TTLCache):
    __setitem__ = TTLCache.set


store = BoundedStore(max_entries=10_000, ttl=3600)
assert compute_missing([1, 2], lambda b: [n * 2 for n in b], store=store, key=str) == [2, 4]
```

## Benchmark

```bash
velopt bench caching.batch_reuse --quick
```

The paragraphs of a document are processed after each of several edits. The results must be equal;
time and the number of items computed (`items_computed`) are compared.

## Time complexity

O(n) lookups for n items, and the function's cost for the missing ones only.

## Space complexity

O(n) for keys and results of the batch. The store grows with the number of different items; give
it a limit if they never end.

## Trade-offs

- If nothing repeats, the keys and lookups are pure overhead, small next to an expensive function
  and large next to a cheap one.
- A digest as the key keeps the store small and hides the content; the content itself is a valid
  key too.
- Functions whose result depends on the whole batch (ranking, normalising) must not be used with
  it.

## Limitations

- `key` must cover everything that changes the result. What it forgets leads to wrong reuse.
- Duplicates in a batch get the same object as result. Do not change results in place.
- Exceptions of `key`, `compute` and the store reach the caller. If writing to the store fails in
  the middle, what was written before stays; it is correct.
- The function decides about its largest batch; split inside it if needed.
- As thread-safe as the store. Two calls at the same time may both compute an item.

## Tests

`tests/caching/batch_reuse` compares the results with the plain call on random batches with many
duplicates, and covers empty batches, a wrong number of results, failures, `None` as a result,
stores that forget at once, and the order in which items are sent.
