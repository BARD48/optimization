# Give up the larger alternative early

`serialization.abandon_larger`

## Problem

To get the smallest result, data is encoded in several ways (compression settings, filters,
formats), each to the end, and all but one are thrown away.

## When to use it

- The result must be exactly the smallest of several encodings, not a good guess.
- The encodings are made piece by piece, and reading the input again is cheap.
- One way usually wins, and you know which.

## Approach

Finish one alternative. Produce each further one piece by piece and drop it as soon as its output is
as long as the best finished one: output only grows.

## Baseline implementation

[baseline.py](baseline.py) finishes every alternative and takes the minimum.

## Optimized implementation

[optimized.py](optimized.py):

1. An alternative is a function that starts its encoding anew and yields output pieces.
2. `smallest` collects the pieces and counts them. At the length of the best one it stops: a tie
   goes to the earlier alternative, so equal is already lost.
3. The iterator of every alternative is closed, also after an error.
4. `compressed` makes an alternative from a compressor factory, fed in blocks.

A container's header counts as soon as it is yielded, and a trailer only at the end. Data the
compressor keeps back arrives late. Both can only delay giving up, never change the answer.

`imaging.adaptive_filter` decides from a sample instead: cheaper, and it can be wrong.

## Usage

```python
import lzma
import zlib
from functools import partial

from velopt.serialization import compressed, smallest

data = b"the same line again and again\n" * 5000
found = smallest(
    [
        compressed(partial(lzma.LZMACompressor, preset=6), data),
        compressed(partial(zlib.compressobj, 9), data),
    ]
)
print(found.index, len(found.data))
```

Run the example with `velopt demo serialization.abandon_larger`.

## Benchmark

```bash
velopt bench serialization.abandon_larger --quick
```

Winner and bytes must be equal. In the three data sets of text the winner is also the slowest way,
and the others are cheap or nearly as small: little is saved. In `far_repeats` one way is far ahead,
and the others are dropped early. `best_last` puts the winner at the end: nothing can be abandoned.
In `noise` every way ends at about the same size, so the others are dropped only near their end.

## Time complexity

At most that of all alternatives, plus a comparison for each piece. The saving is the part of each
losing encoding after it has reached the best length.

## Space complexity

The best output and the current one, each no longer than about the best plus one piece; the first
one in full. Compressor states come on top, one at a time.

## Trade-offs

- A loser that is only a little larger runs almost to the end. What is saved is worth something only
  if the losers are much larger and cost much time.
- In the wrong order (weakest first) each alternative beats the one before and nothing is saved.
- Many compressors write rarely: for input smaller than their internal block, all output comes at
  the end, and only the flush remains to be skipped, which is where much of the work is.
- Running the alternatives at the same time on several processors can be quicker on the clock, at
  the full price in processor time.

## Limitations

- The output must only grow. A format that rewrites a header at the front afterwards is fine if the
  header keeps its length; one that can shrink its output is not.
- An error that an abandoned alternative would have raised later is never raised.
- The source must give the same bytes to every alternative.
- The winner is held in memory.
- `ValueError` without alternatives or for a block below 1. No shared state.

## Tests

`tests/serialization/abandon_larger` compares with finishing everything for zlib, bz2 and lzma
settings and for made-up encoders with ties, counts the input each one was given, and covers
closing and errors.
