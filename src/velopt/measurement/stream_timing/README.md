# Timing a stream

`measurement.stream_timing`

## Problem

An answer arrives in pieces: tokens, rows, lines of a log. One duration for the whole cannot tell a
steady answer from one that started late or stood still in the middle. Timing only the first piece
hides everything that follows. And if readers who gave up are counted with the rest, a slow service
looks fast.

## When to use it

- Answers are streamed to a person, or to a program that works on the pieces.
- You need to know whether the start, the flow or the length is the problem.
- Some readers leave early, or streams break.

## Approach

Wrap the stream. Hand every item on as it is, note when it came, and keep the time to the first item,
the gaps between items and the end. Put streams that did not reach their end in a list of their own.

## Baseline implementation

[baseline.py](baseline.py) records one duration for each stream, also for those that were left.

## Optimized implementation

[optimized.py](optimized.py):

1. The time starts when the stream is handed to `timed`, not when the first item is asked for.
2. Every item is the same object as before, and errors, the end and a generator's return value pass
   through.
3. The longest and the mean gap are computed as items pass; no list of gaps is kept.
4. `is_item` tells content from signs of life, such as the empty comments that keep a connection open.
   They pass through, but do not end the wait for the first item and do not shorten a gap.
5. `held` is the time in which the stream waited for its reader. If it makes up most of `total`, the
   reader is slow, not the source.
6. The outcome is `complete`, `abandoned` (closed, dropped or cancelled by the reader) or `failed` (the
   source raised). Only the first goes into `completed`.

## Usage

```python
import asyncio

from velopt.measurement import StreamTimer

timer = StreamTimer(is_item=lambda piece: piece != "")


async def answer():
    for piece in ["", "Hello", "", " world"]:  # empty: only a sign of life
        await asyncio.sleep(0.001)
        yield piece


async def main():
    async for piece in timer.timed_async(answer()):
        print(piece, end="")


asyncio.run(main())
timing = timer.completed[-1]
print()
print(timing.items, timing.signs_of_life, timing.first, timing.longest_gap, timing.total)

for line in timer.timed(iter(["a", "b"])):  # the same without asyncio
    print(line)
```

## Benchmark

```bash
velopt bench measurement.stream_timing --quick
```

Simulated streams take the same time altogether; some start late, some stand still. `misjudged` counts
those that a timer cannot tell from a steady one. The run time is the cost of the timers.

## Time complexity

O(1) for each item: two readings of the clock and one call of `is_item`.

## Space complexity

O(1) for each running stream, and the last `keep` timings of both kinds.

## Trade-offs

- Each item costs more than the item itself if items are cheap, as in an in-memory loop. Wrap streams
  that wait for something, not computations.
- If only the total matters, one duration is enough.
- A gap that is caused by the reader counts as a gap as well: whoever waits at the end feels both.
  Compare it with `held`.

## Limitations

- A stream that is never started leaves no record.
- A reader that leaves an `async for` with `break` leaves the wrapper open until the event loop clears it
  away, and only then is the timing recorded. Use `contextlib.aclosing` to close it at once.
- Leaving the wrapper closes the stream if it is a generator. Other iterators, files for example, are
  left as they are.
- Values cannot be sent into a generator through the wrapper.
- `ValueError` for `keep` below 1. An error of `is_item` passes through as an error of the stream.
- One timer can serve many threads and tasks. Each stream has one reader, as without the wrapper.

## Tests

`tests/measurement/stream_timing` plays streams on a clock of its own, for `for` and `async for`: the
figures, identical items, signs of life, slow readers, empty streams, errors, early ends,
cancellation, closing, and many streams at once.
