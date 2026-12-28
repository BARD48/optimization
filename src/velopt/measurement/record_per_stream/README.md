# One record per stream

`measurement.record_per_stream`

## Problem

An answer is streamed word by word, and the tracing library writes an event for every word. A single
answer fills hundreds of kilobytes of trace. The events cost processor time in the middle of the
stream, and the question "how long until the first word?" needs a query over all of them.

## When to use it

- Answers, downloads or rows are passed on in many small pieces.
- The trace is asked for counts, sizes and times, not for single pieces.
- Readers can leave early, and somebody wants to know how often that happens.

## Approach

Let the pieces pass through a thin wrapper that keeps a few numbers. Write one record when the
stream ends, however it ends.

## Baseline implementation

[baseline.py](baseline.py) emits an event for every piece.

## Optimized implementation

[optimized.py](optimized.py), `record_stream` for async and `record_iterator` for ordinary
iterators:

1. Each piece is counted, measured with `size`, and passed on unchanged.
2. The times of the first and of the last piece are kept.
3. At the end one `StreamRecord` is given to `emit`: `complete`, `failed` with the type of the
   error, or `aborted` if the reader left or was cancelled.
4. When the reader leaves, the source is closed first.
5. If `emit` fails, the error is logged and the stream is not disturbed.

## Usage

```python
import asyncio

from velopt.measurement import record_stream


async def answer():
    for word in ("one ", "record ", "for ", "all"):
        await asyncio.sleep(0.001)
        yield word


async def handle(records):
    stream = record_stream(answer(), records.append, name="answer")
    return "".join([piece async for piece in stream])


records = []
print(asyncio.run(handle(records)))
print(records[0].outcome, records[0].pieces, "pieces,", records[0].size, "letters")
print("first piece came before the last:", records[0].first_after < records[0].last_after)
```

If the reader may stop early, wrap the stream: `async with contextlib.aclosing(...) as stream:`.

| Argument | Meaning |
|---|---|
| `emit` | gets the record; an ordinary function that returns quickly |
| `size` | size of a piece, `len` by default |
| `name` | what the record is called |

## Benchmark

```bash
velopt bench measurement.record_per_stream --quick
```

Streams of short words with their trace written as JSON. All variants must deliver the same text;
`records` and `trace_bytes` show the volume, and a variant without telemetry the price of reading
alone.

## Time complexity

O(1) for each piece, and one record.

## Space complexity

O(1) for each stream in progress.

## Trade-offs

- Pauses in the middle of a stream are not visible, only its first, last and total time. Add a
  histogram of the gaps if stalls matter.
- While a stream runs there is no record of it. For streams that last hours, write one now and then.
- For streams of three large pieces, events for each of them are fine.

## Limitations

- **A reader that breaks out of the loop without closing the stream** leaves the record to the
  garbage collector and the event loop: it comes later. Use `aclosing`.
- The time includes the time the reader takes for each piece.
- `emit` runs in the reader's task. Put the record into a queue if writing it is slow.
- Only the type of an error is kept, because messages may hold content.
- A cancelled reader gives `aborted`; the cancellation goes on.
- One reader per stream. Different streams are independent of each other.

## Tests

`tests/measurement/record_per_stream` checks unchanged pieces, all three outcomes, cancellation,
closing of the source, failing `emit` and `size` functions, empty streams, and times with a made-up
clock, for both versions.
