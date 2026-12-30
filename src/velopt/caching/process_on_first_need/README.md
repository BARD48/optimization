# Process on first need

`caching.process_on_first_need`

## Problem

Every item that is found (a file, a page, an attachment) is fully processed, although most are
never asked for. Leaving them out saves the work, and then the one that is asked for is missing.

## When to use it

- Processing an item costs much more than describing it, and most items are not used.
- A description (name, title, size) is enough to list and find an item.
- A caller can wait a moment, or come back.

`lazy_bodies` loads existing bodies on demand, `render_on_need` renders only the pages that need it
and `usable_first` publishes early and enriches all items; this defers the processing itself to the
first request.

## Approach

Store the description at discovery. At the first request start the processing once, wait for a
limited time and keep the result.

## Baseline implementation

[baseline.py](baseline.py) processes every item when it is discovered.

## Optimized implementation

[optimized.py](optimized.py): `OnNeed.discover` stores a description. `get` starts at most
`max_items` runs, waits at most `max_wait` seconds and returns each item with its state:
`discovered`, `queued`, `ready` or `failed`. `listing` starts nothing. `allowed` filters both.

## Usage

```python
from velopt.caching import ItemState, OnNeed

store = OnNeed(lambda item, name: name.upper())
store.discover(1, "report")
store.discover(2, "notes")
view = store.get([1], max_wait=5)[0]
assert (view.state, view.result) == (ItemState.READY, "REPORT")
assert store.listing()[1].state is ItemState.DISCOVERED
store.close()
```

## Benchmark

```bash
velopt bench caching.process_on_first_need --quick
```

Many items are found and few asked for. The items processed and the time are compared; the
answers must be the same.

## Time complexity

O(1) per discovery, one processing run per item asked for, `listing` O(items).

## Space complexity

One entry per discovered item, with its result once processed.

## Trade-offs

- The first caller of an item waits, or gets it later.
- Searching inside the content is not possible before processing.
- If most items are used anyway, process them in the background instead.

## Limitations

- In memory and in one process; results are never evicted.
- A processing run cannot be cancelled once started.
- `allowed` must be cheap and is asked on every call.
- Raises `ValueError` for negative bounds; failures are reported per item, not raised.

## Tests

`tests/caching/process_on_first_need` covers the states, one run for concurrent callers, the
bounds, work that outlasts the wait, retries, changed descriptions, access and closing.
