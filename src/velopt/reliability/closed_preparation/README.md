# Close a long preparation and go on from it

`reliability.closed_preparation`

## Problem

A producer first works something out for itself, a plan or a draft between two markers, and then
writes the visible part. Sometimes the first phase eats the whole budget. Stopping and starting
over without it throws away what was worked out.

## When to use it

- The preparation is part of the output, with a marker that ends it.
- The producer accepts the beginning of an output and writes only what follows.
- What it prepared helps the visible part.

Related: `reliability.first_output_budget` gives up the preparation and calls again without it;
here the second call starts from it. `reliability.continue_from_partial` goes on after an output
was interrupted, with whatever it held; here the stop is deliberate and the partial output is
edited first, so that the producer finds its preparation closed and writes the visible part.

## Approach

Give the preparation a budget of its own in size and time. When it is exceeded, stop the stream,
close the preparation inside the partial output with a short note and the closing marker, and ask
the producer to continue from that. Only a producer that cannot continue starts again without it.

## Baseline implementation

[baseline.py](baseline.py) stops at the same budget and starts over without the preparation.

## Optimized implementation

[optimized.py](optimized.py), `close_preparation`:

1. The preparation and its markers are never handed out, however the chunks cut them.
2. The phase budget ends with the closing marker. A chunk that completes the marker is never cut.
3. On a cut, the stream is closed first. A half-arrived closing marker is removed from the
   preparation, then the note and one closing marker are added.
4. `resume` gets that text. A closing marker or a new preparation at the start of its answer is
   dropped. With `resume=None`, `start(False)` is read instead.
5. A stream that ends inside the preparation is treated the same way.
6. The total budgets cover both calls. There is never a third call.
7. `report` holds what arrived from each call and what each reported.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.reliability import close_preparation


async def write(with_plan):
    yield "<plan>" if with_plan else ""
    while with_plan:
        yield "more ideas; "
    yield "The answer."


async def go_on(partial):
    yield "The answer, from the plan."


async def main():
    items = close_preparation(write, go_on, opening="<plan>", closing="</plan>", phase_size=100)
    async with aclosing(items):
        print("".join([piece async for piece in items]))


asyncio.run(main())
```

A chunk is a `str`, or a mapping with usage figures of the producer.

## Benchmark

```bash
velopt bench reliability.closed_preparation --quick
```

Fake producers whose preparation sometimes does not end. The visible words must be equal.
`words_produced` is the same for both, because a fake answer cannot use a plan;
`plan_words_kept` is what starting over would have thrown away, and `words_read_again` is what
keeping it costs as input of the second call.

## Time complexity

O(characters received).

## Space complexity

O(preparation), kept until it ends.

## Trade-offs

- **It does not save output.** It keeps work that was paid for, at the price of reading it again.
  Whether the visible part is better for it has to be measured on real output.
- A preparation that went wrong (a loop) is carried into the second call. Say so in the note, or
  start over instead.
- A preparation that is long for a good reason is cut. Set the budget well above what good runs
  need.

## Limitations

- **That `resume` really continues is your statement.** One that writes the whole output again is
  not recognised beyond its leading markers.
- A closing marker written inside the preparation as ordinary text ends the preparation there.
- A second preparation later in the visible part is not recognised.
- Visible text of a continuation that itself starts with one of the markers is dropped with it.
- The usage of a call that was stopped is usually not reported by the producer; `received` counts
  what arrived.
- An interruption of the visible part is not continued. Combine with
  `reliability.continue_from_partial` for that.
- `ValueError` for an empty closing marker, a note that holds it, or wrong budgets, raised when the
  first piece is asked for. `PreparationOverrun` when there is no complete output.
- For one event loop.

## Tests

`tests/reliability/closed_preparation` cuts the output into chunks in every way, lets the marker
arrive during the cut, and covers both budgets, both ways of the second call, usage, closing of
streams, cancellation and errors.
