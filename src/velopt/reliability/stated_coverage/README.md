# An answer that says what it covers

`reliability.stated_coverage`

## Problem

A figure comes from a store that may be switched off, or that keeps less history than the question
asks for. The reader gets a zero, a blank or a sum over a part of the period, and takes it for the
whole. "No sales last year" and "we keep thirty days" look the same.

## When to use it

- Figures for a period come from stores with limited history, or from optional ones.
- There is more than one source for a figure, in an order of preference.
- Somebody decides something by the number: a person, a bill, an alarm.

## Approach

Every source declares how far back it can see and whether it is usable now. The answer is a value
with its source and its period, or an explicit "unavailable, because ...". Nothing else exists, so
an unusable source cannot turn into a zero.

## Baseline implementation

[baseline.py](baseline.py) returns zero when the store is off or fails, and otherwise whatever the
store has, under the period that was asked for.

## Optimized implementation

[optimized.py](optimized.py):

1. `measure` takes sources in the order of preference and uses the first that covers the period.
2. If none covers it, the caller has chosen: `short="refuse"` (the default) or `short="cut"`, which
   takes the source that holds most of the period and says which part.
3. A source that raises, returns `None` or drops a part of the period while being read is named in
   the result, and the next one is tried.
4. A `Figure` says whether it is a fall-back and whether that source defines the figure as the first
   one does. A source other than the first must declare this; the default is that it does not.
5. `combine` keeps the weakest: one missing part makes the whole missing. Parts over different
   periods are refused, because their sum would be about no period at all; `common_period` gives
   the period to measure again.
6. `render` writes the line for a reader from the whole answer, so a cut total cannot appear under
   the asked period. `to_record` and `from_record` keep all fields through a cache.

## Usage

```python
from datetime import date

from velopt.reliability import Period, Source, measure, render

orders = Source("orders", read=lambda period: 12, since=lambda: date(2030, 3, 1))
asked = Period(date(2030, 1, 1), date(2030, 4, 1))

assert render(measure([orders], asked), "Orders") == (
    "Orders, 2030-01-01 to 2030-03-31: unavailable, because orders: holds only "
    "2030-03-01 to 2030-03-31"
)
assert render(measure([orders], asked, short="cut"), "Orders") == (
    "Orders, 2030-03-01 to 2030-03-31 only (asked for 2030-01-01 to 2030-03-31): 12"
)
```

## Benchmark

```bash
velopt bench reliability.stated_coverage --quick
```

Questions about periods of many lengths, against a store that keeps a part of the history and is
sometimes off. Where the new answer claims the whole period, both must show the same number.
`wrong_without_saying` counts numbers that differ from the truth and do not show it.

## Time complexity

O(s) calls to look at s sources, and usually one read. Failing sources add one read each.

## Space complexity

The answer and one reason for each source.

## Trade-offs

- Every reader of a figure has to handle two shapes and a period. That is the point, and it is more
  code than a number.
- "Refuse" hides data that exists; "cut" shows a figure that may be compared with others by
  mistake. Choose per question.
- Asking each source what it holds costs a call. Cache that answer briefly if it is costly.

## Limitations

- It believes what a source declares. A store with holes inside its history needs a `read` that
  raises for them.
- Coverage is in whole days. It does not say whether the newest day is complete: give `until`.
- A period cannot be checked against a second change of the store after the read has been
  verified.
- `to_record` takes the value as it is; encode values that your cache cannot hold. Put the asked
  period into the key, and keep an `Unavailable` only briefly.
- The texts of `unusable` are shown to readers; do not put internal details into them. Of
  exceptions only the name of the type is kept. `BaseException`s such as cancellation pass through.
- Synchronous. No state, so as thread-safe as the sources.

## Tests

`tests/reliability/stated_coverage` compares random sources, periods and failures with a plain
model, and covers every way of falling back, the borders of a period, a window that moves during
the read, combination, rendering and the round trip through a record.
