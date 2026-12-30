# Isolating the items of a sweep

`reliability.item_isolation`

## Problem

A nightly job goes through all records. One of them is broken, the loop raises, and every record
after it stays undone, again each night. Catching everything instead hides failures, swallows the
request to stop, and hammers a dead service with thousands of hopeless calls.

## When to use it

- A loop over many independent items: sending, converting, cleaning up, re-indexing.
- The next run would meet the same bad item again.

## Approach

Guard each item on its own, count what fails, and keep the first reasons. Stop when many fail in a
row: that is a broken dependency. Let through what does not belong to an item, such as lack of
memory, a request to stop, or cancellation.

## Baseline implementation

[baseline.py](baseline.py) is a plain loop. The first exception ends it.

## Optimized implementation

[optimized.py](optimized.py) offers `sweep` and `sweep_async`. Both return a `SweepReport`:

| Field | Meaning |
|---|---|
| `done`, `failed` | how many items; always complete |
| `failures` | index, name, exception type and message of the first `keep_failures` |
| `stopped` | `max_in_a_row` items in a row failed, the rest was not touched |

Reasons are kept as short text. An exception object would hold every variable of its call stack.

## Usage

```python
from velopt.reliability import sweep

prices = {"apple": "1.20", "pear": "??", "plum": "0.80"}
total = []
report = sweep(
    prices,
    lambda name: total.append(float(prices[name])),
    describe=lambda name: name,
)
print(report.done, "done,", report.failed, "failed")
for failure in report.failures:
    print(failure.item, failure.kind, failure.message)
```

Run the example with `velopt demo reliability.item_isolation`.

## Benchmark

```bash
velopt bench reliability.item_isolation --quick
```

Documents are parsed, a few of which are damaged. What the plain loop finished before it ended must
have been finished by the sweep as well, in the same order. Reported is how many documents each of
them finished.

## Time complexity

O(n) calls of `work`. Entering a `try` block costs next to nothing.

## Space complexity

At most `keep_failures` short texts, for any number of items.

## Trade-offs

- A caller that ignores the report hides the failures. Log it, or raise if `not report.ok`.
- If later items depend on earlier ones, or all of them must succeed together, a plain loop inside
  a transaction is right and this is wrong.
- `max_in_a_row` is a guess: too small, and a cluster of bad items ends the sweep.

## Limitations

- An item that fails halfway has done half its work. Make `work` atomic or safe to repeat.
- `MemoryError`, `KeyboardInterrupt`, `SystemExit` and `asyncio.CancelledError` propagate, and the
  report is lost then. So do errors of the iterable itself.
- `concurrent.futures.CancelledError`, raised by a future that somebody cancelled, is an ordinary
  `Exception` and counts against the item.
- Messages of exceptions may quote the item's content. Mind that before logging them.
- One item at a time. No retry. Each call has its own state, so calls from several threads or tasks
  do not disturb each other.

## Tests

`tests/reliability/item_isolation` covers both functions with the same cases: random failures
against a plain count, the bound on kept failures, the stop rule, errors that must propagate,
cancellation, and items that cannot be printed.
