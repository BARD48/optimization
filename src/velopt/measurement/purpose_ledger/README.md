# Ledger by purpose

`measurement.purpose_ledger`

## Problem

A program calls a paid or slow service from many places. The bill shows the number of calls and the
volume. Nobody knows which step causes most of it, so the answer everybody can see is made shorter,
while a helper in the background uses three quarters of the volume.

## When to use it

- Calls of a model, a remote interface or a large query are made for several reasons.
- All of them go through one function, or a few.
- Costs have to be reduced, or a budget has to be kept.

## Approach

The step that knows the reason names it once. The place that makes the call reports sizes, retries
and the time to the first output. A context variable connects the two. Sums are kept for each
purpose.

## Baseline implementation

[baseline.py](baseline.py) counts calls and volume for the whole program.

## Optimized implementation

[optimized.py](optimized.py), the class `PurposeLedger`:

1. `purpose(name)` puts a name on the context for the length of a block. Nested names are joined to
   a path.
2. `call(sent)` opens a call; `received(size)` and `retry()` add to it.
3. When the block ends, normally or not, the call is booked under the path that was valid at its
   start.
4. Each call is booked exactly once, so the entries add up to `total()`.
5. Beyond `max_purposes` new paths are booked as `(other)`, and calls without a purpose as
   `(unnamed)`.

## Usage

```python
from velopt.measurement import PurposeLedger

ledger = PurposeLedger()


def ask(question):
    with ledger.call(sent=len(question)) as call:
        answer = question[::-1]  # the costly call
        call.received(len(answer))
        return answer


with ledger.purpose("answer"):
    ask("a long question " * 10)
    with ledger.purpose("rank"):
        for number in range(5):
            ask(f"candidate {number} " * 20)
ask("nobody knows why")

for purpose, entry in ledger.totals().items():
    print(f"{purpose:15} {entry.calls} calls, {entry.sent + entry.received} characters")
print("in all:", ledger.total().calls)
```

| Field | Meaning |
|---|---|
| `calls`, `failed`, `retries` | how often |
| `sent`, `received` | the volume, with everything that was sent again |
| `seconds` | time in calls, added up |
| `mean_first_output` | mean time until the first output |

## Benchmark

```bash
velopt bench measurement.purpose_ledger --quick
```

Both variants book the same made-up calls and must arrive at the same totals. The calls cost
nothing, so what is timed is the bookkeeping.

## Time complexity

O(1) for each call and each purpose; O(p log p) for a report on p purposes.

## Space complexity

O(`max_purposes`).

## Trade-offs

- For a single call of a few microseconds the bookkeeping is too much. It is meant for calls that
  wait for a network or cost money.
- Sums do not show single slow calls. Put durations into a histogram as well, see
  `measurement.mergeable_histogram`.
- If only one step makes calls, the total says it all.

## Limitations

- **Purposes are fixed names in the code.** Names built from user input fill the ledger with
  entries, and may put content into it.
- Content is never stored. Sizes can still tell something about it.
- Calls in progress are not in the totals; a call that never ends is never booked.
- `retry()` assumes that the same amount is sent again.
- Threads started by hand begin without a purpose. Tasks and `asyncio.to_thread` inherit it.
- Do not open `purpose` in a generator that somebody else reads: it would stay valid for the reader.
- Safe for threads and tasks; an `OpenCall` belongs to the one that opened it. `ValueError` for
  `max_purposes` below 1.

## Tests

`tests/measurement/purpose_ledger` checks that entries add up to the totals under threads and tasks,
and covers nesting, the limit, failures, cancellation, retries and the first output with a made-up
clock.
