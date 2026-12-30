# Stop a text that loops

`documents.repetition_stop`

## Problem

A model that writes text, or reads it from an image, sometimes falls into a loop and repeats one
passage until it reaches its length limit. Every repeated piece costs as much time as a useful one,
and the result is a page of copies that somebody has to clean up.

## When to use it

- You receive generated text in pieces and can stop the generator.
- The length limit has to be high, because some texts really are long.

## Approach

Watch the end of the text while it arrives. As soon as it consists of enough exact copies of one
passage, stop, and cut the text after the first copy.

## Baseline implementation

[baseline.py](baseline.py) reads until the generator ends.

## Optimized implementation

[optimized.py](optimized.py): `RepetitionGuard` keeps only the last few thousand characters. For
each chunk it

1. searches the last characters of the text in the window just before them; the distance between
   the two places is a possible period;
2. checks that the end of the text really has this period, for long enough and often enough;
3. walks back to the character where the repetition began.

`read_until_loop` reads the chunks through a guard, stops at a loop, closes the generator, and
keeps the text before the loop and one copy of the repeated passage.

## Usage

```python
from velopt.documents import RepetitionGuard, read_until_loop

pieces = ["All is well. "] + ["Goodbye. "] * 5000
result = read_until_loop(iter(pieces), RepetitionGuard(min_characters=200, min_repeats=5))
print(result.text, result.loop, result.characters_read)
```

| Argument | Meaning |
|---|---|
| `max_period` | the longest passage that is recognised as repeated |
| `min_characters` | the repetition must fill at least this much |
| `min_repeats` | and consist of at least this many copies |

`guard.feed(chunk)` returns the loop or `None`, for use inside your own reading loop.

## Benchmark

```bash
velopt bench documents.repetition_stop --quick
```

Three texts arrive a few characters at a time; one of them loops. Texts without a loop must be kept
whole, and of the other only further copies may be missing. The figure to read is the number of
characters read. The generator in the benchmark costs nothing, so the time shows only what the
guard itself costs.

## Time complexity

For each chunk O(chunk + window), where the window is `max(max_period × min_repeats,
min_characters)`, however long the text is. Most of it runs inside string methods.

## Space complexity

O(window) in the guard. `read_until_loop` also keeps the text, as the baseline does.

## Trade-offs

- The guard costs a little for every chunk. If producing text is as cheap as reading a file, it
  slows the reading down and saves nothing.
- Low limits stop earlier and are wrong more often. A table with many identical rows is a
  repetition too: raise `min_characters` if your texts contain such tables.
- Feed it larger chunks to lower its cost; the loop is then noticed a little later.

## Limitations

- **Only exact copies count.** A loop with a counter in it ("1.", "2.", "3.") or with small changes
  is not noticed.
  For output with a markup, `documents.broken_unit_stop` also catches some loops that are not
  exact.
- The repeated passage may begin a few characters earlier than a reader would say, if the text just
  before it happens to match its end. The kept text is the same up to that point.
- After a loop was found, the guard ignores further chunks. Use a new guard for each text.
- An error of the generator is raised, and what was read before it is lost unless you keep it.
- One guard belongs to one text and one thread. `ValueError` for limits that make no sense.

## Tests

`tests/documents/repetition_stop` compares the guard with a plain search over all periods on random
texts and random chunk sizes, checks the limits exactly, tables and separators below them, where a
loop begins, very long chunks, that the work does not grow with the text, and that the generator is
closed and not asked again.
