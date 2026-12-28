# Pipelined pieces

`concurrency.pipelined_pieces`

## Problem

One stage writes a text bit by bit, the next one is slow: it translates, checks, stores or speaks
it. If the second waits for the whole text, the two times add up, and nothing can be shown or heard
before the last word has been written.

## When to use it

- The result grows while it is made, and consists of pieces that can be used alone: sentences,
  paragraphs, records, lines.
- The next stage takes noticeable time for each piece, and may work on several at once.
- What counts is the time to the first piece, or the time until everything is done.

## Approach

A piece that is closed will not change any more. Send it on at that moment. Deliver the results in
the order of the text, whatever the order in which they are ready.

## Baseline implementation

[baseline.py](baseline.py) collects the whole text, cuts it into the same pieces and then runs the
stage, several at a time.

## Optimized implementation

[optimized.py](optimized.py):

1. A reader task takes the parts from the source and cuts off each piece that is closed. For
   sentences that means: a full stop and the space behind it. Without the space, "3." could still
   become "3.14".
2. Up to `in_flight` pieces are worked on at the same time. A finished piece that was not fetched
   yet still counts, so a slow reader holds back the stage.
3. Pieces are yielded in order.
4. A very short first piece waits up to `hold` seconds for the next one, and both go together.
   The first piece is the one somebody waits for; the others have time anyway.
5. A `Correction` takes back pieces that were not delivered yet: their work is cancelled, and the
   corrected text is cut again.
6. When the source ends, the rest is sent, closed or not.

## Usage

```python
import asyncio

from velopt.concurrency import PieceStream


async def write():  # any source that yields more text
    for word in "A first sentence. Then a second one. And the rest".split():
        await asyncio.sleep(0.001)
        yield word + " "


async def translate(sentence):
    await asyncio.sleep(0.01)
    return sentence.upper()


async def main():
    async for piece in PieceStream(translate, in_flight=3).over(write()):
        print(repr(piece.text), "->", repr(piece.result))


asyncio.run(main())
```

If the source notices that something was wrong, it yields `Correction(keep, text)`: the first `keep`
characters stay, `text` follows. For other pieces than sentences pass `closed_end`, a function that
says where the first closed piece ends; for lines, `lambda text: text.find("\n") + 1`.

## Benchmark

```bash
velopt bench concurrency.pipelined_pieces --quick
```

A simulated text with some corrections and a slow stage. Both variants give the same text and the
same result. `stage_calls` shows the price: work on pieces that were corrected afterwards.

## Time complexity

For each part that arrives, O(length of the text that is not closed yet).

## Space complexity

O(text that was not delivered). At most `in_flight` calls of the stage are held.

## Trade-offs

- The stage sees one piece at a time. If it needs the whole text to do well, as a summary does, or
  charges for each call, wait for the end.
- Many corrections close to the end of the text mean work that is thrown away.
- If the source is much faster than the stage, little is gained apart from the first piece.
- The source is never held back. If it outruns the stage, the text that waits is kept in memory.

## Limitations

- What was delivered cannot be taken back. A correction that reaches into it raises
  `CorrectionTooLate`, and nothing more is delivered.
- `sentence_end` is a simple rule. It cuts after abbreviations followed by a space, and does not
  know scripts without spaces.
- An error of the stage is raised in the place of its piece, and the rest is cancelled. An error
  of the source is raised after the pieces that were closed before it.
- If you stop reading early, close the generator, for example with `contextlib.aclosing`. All tasks
  are then cancelled and awaited, and the source is closed.
- The stage must react to cancellation; a withdrawn piece keeps its place until it has ended.
- `ValueError` for limits that make no sense and for a `Correction` that keeps more than there is.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/pipelined_pieces` checks that random texts, cuts and corrections always give the
whole text in order, the bound on parallel work, the short first piece, late corrections, errors on
both sides, cancellation, and that no task is left.
