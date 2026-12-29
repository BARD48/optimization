# Compute inside the stream

`io.inline_operations`

## Problem

A producer of streamed text needs an exact computed value in the middle of its output. It guesses
the value, or it asks for it in a separate tool step, which costs a second full run of the producer
for every such text.

## When to use it

- Text is generated piece by piece, and some values in it must be computed, not guessed.
- The producer can be told to write an expression in a marked form.
- The value can be computed at once, from the expression alone.

## Approach

The producer writes only the expression, marked, where the result belongs. The relay between it and
the reader holds back what may be a marker, computes the expression and passes on the value.
Where the producer can continue a given beginning, stop it after the value and let it go on from
there, so that what follows rests on the real number.

## Baseline implementation

[baseline.py](baseline.py) is a tool step: one run to learn the expressions, one more with their
values. The reader sees nothing before the second run.

## Optimized implementation

[optimized.py](optimized.py), `InlineOperations`, for one text:

1. Text goes on as soon as it cannot be part of a marker. A possible beginning of `{{=` waits.
2. An opened marker waits for `}}`, for at most `limit` characters.
3. A complete marker is replaced by the value. An expression that cannot be computed becomes a
   stated plain text; nothing is raised.
4. An opening that is not closed within the limit, or before the end, is ordinary text and is
   passed on. The same holds for half an opening at the end of the text.
5. A space keeps a value apart from a digit next to it, also over a `.` or `,`.
6. With `resume`, the old producer is closed after a value and `resume(text_so_far, results)`
   writes the rest, at most `continuations` times. Then values are only put in.

The default `evaluate` is `arithmetic`: numbers, `+ - * /`, brackets and unary signs, exact
fractions, no powers, limits on length, depth and size. The expression is parsed, never executed.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.io import InlineOperations


async def write():
    for chunk in ("Together {", "{=0.1+0.", "2}} litres."):
        yield chunk


async def main():
    relay = InlineOperations()
    async with aclosing(relay.stream(write)) as stream:
        text = "".join([piece async for piece in stream])
    assert text == "Together 0.3 litres." and relay.usage.runs == 1


asyncio.run(main())
```

## Benchmark

```bash
velopt bench io.inline_operations --quick
```

A deterministic producer writes texts with sums in them. Compared are a tool step, putting values
in, and putting them in with a continuation after each. The final words must be equal. Counted are
runs of the producer and the tokens it reads and writes; time says little here. A text without any
expression is included: there nothing is gained.

## Time complexity

O(n) for the text, plus up to `limit` characters searched again for each piece while a marker is
open. A continuation reads the text so far again.

## Space complexity

O(limit + piece). With `resume`, also the text so far.

## Trade-offs

- Without continuation there is one run, but the producer never learns the value: a sentence such
  as "which is more than a hundred" after it is still a guess.
- With continuation there is one run for each value. With two or more values in a text that is
  more runs than a tool step needs, and each reads the request again. It is cheap where a service
  keeps the beginning cached.
- The producer is stopped even if nothing was to follow the value.
- For texts without a marker the relay gains nothing.

## Limitations

- The producer must write the marker form. A guessed number without a marker is not noticed.
- A text that wants to show the marker itself cannot: choose other markers.
- A marker of more than `limit` characters, or one that is never closed, reaches the reader as
  text.
- `resume` must write only what comes after the given text; repeated words are not removed. A
  space after the value may be there or not, as the producer writes it.
- A custom `evaluate` runs on the event loop and must be quick and safe by itself.
- Only computed values lead to a continuation, failed ones do not.
- If a producer raises, the error is passed on and held text is lost.
- One object for one text and one consumer.

## Tests

`tests/io/inline_operations` compares with a replacement in the whole text for every cut in two and
three and for random cuts, checks that no part of a marker is released early, the limit, failing
and hostile expressions, neighbouring digits, continuations with their cap, the order of closing
and starting, errors and cancellation, and the arithmetic against exact fractions.
