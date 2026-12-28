# Split units at structural borders

`serialization.split_units`

## Problem

Work is planned in units: a page, a paragraph, a cell of a table. The next step has a limit for one
unit: a model its context, a column its length, a queue its message size. Nearly all units are far
below it, so nobody checks, until one is a hundred times larger than usual and fails, or is cut
silently.

## When to use it

- A limit exists downstream and the size of the input is not in your hands.
- The parts can be processed one by one, and meaning is lost when a cut falls inside a sentence.

## Approach

Check the limit at one place. A unit that is too large is cut at the strongest border that the text
offers near the end of what fits.

## Baseline implementation

[baseline.py](baseline.py): `trust` passes the unit on as it is. `slices` keeps the limit, but cuts
every n characters, in the middle of words.

## Optimized implementation

[optimized.py](optimized.py), from the beginning of the text to its end:

1. Find how much fits. For the number of characters that is an addition. For another measure the
   length is doubled until it is too much, then the difference is halved.
2. In the second half of this window look for the last border between paragraphs, else lines, else
   sentences, else words. Only if there is none, look in the first half. Taking the strongest border
   anywhere would give many tiny parts.
3. Without any border, cut between two characters, but not inside a line end, and not between a
   letter and its accent if that can be avoided.
4. Separators stay at the end of the part before the cut. Joining the parts gives the input back.

With a measure of your own every part is measured once more after the cut, because some measures,
such as the tokens of a tokenizer, can grow when text is taken away.

## Usage

```python
from velopt.serialization import split_bounded

page = "First paragraph. It is short.\n\nSecond paragraph, which goes on. And on."
for part in split_bounded(page, 45):
    print(repr(part))

parts = split_bounded("grün " * 100, 64, measure=lambda piece: len(piece.encode()))
print(max(len(part.encode()) for part in parts))
```

Run the example with `velopt demo serialization.split_units`.

## Benchmark

```bash
velopt bench serialization.split_units --quick
```

The figures to look at are `longest_part`, which has to be within the limit, and `words_cut`.

## Time complexity

O(n) for the number of characters. With a measure of your own, O(log(part)) calls per part, none on
a piece longer than about twice a part.

## Space complexity

O(n) for the parts.

## Trade-offs

- Parts are not filled to the limit, so there are more of them than with fixed slices: at worst
  about twice as many in a text with ordinary borders.
- Each part loses its neighbours. If a step needs context, add an overlap or a heading afterwards
  and leave room for it in the limit.

## Limitations

- The borders are typographic. An abbreviation followed by a space looks like the end of a sentence.
  Tables, code and markup are cut between lines at best; their headers are not repeated.
- `ValueError` if a single character already exceeds the limit. The limit always wins over keeping a
  character and its accents together.
- A measure that falls when text is added gives parts within the limit, but not the longest ones.
- Characters mean code points. Clusters are kept together for line ends, combining marks, variation
  selectors and joined emoji only.
- The whole text must be in memory. A pure function, safe in any thread; it blocks for the time it
  computes.

## Tests

`tests/serialization/split_units` checks each kind of border, random texts with limits from one
character on, a measure in bytes and one that shrinks, texts made of nothing but separators, and how
often a measure is called.
