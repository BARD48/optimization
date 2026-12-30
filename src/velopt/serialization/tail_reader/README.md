# Keeping only the tail of a stream

`serialization.tail_reader`

## Problem

A long stream is passed on chunk by chunk, but its last few bytes matter to the program: a count, a
checksum, a final status. The usual code keeps every chunk and joins them at the end, so the memory for each
stream grows with its length.

## When to use it

- The interesting part is at the end, and there is a known upper bound for its size.
- Many streams are open at the same time, or their length has no bound.

## Approach

Keep the last bytes in a buffer of fixed size. When asked for the trailer, answer only if the kept part
proves the answer; otherwise say that it is not known.

## Baseline implementation

[baseline.py](baseline.py) collects the chunks in a list and joins them to look for the marker.

## Optimized implementation

[optimized.py](optimized.py):

1. Appends each chunk to a `bytearray`. When it is twice as large as the tail, the front is cut off, so
   each byte is moved a bounded number of times.
2. Of a chunk larger than the tail, only its end is copied.
3. `after_last(marker)` searches from the back. The last marker in the tail is the last one of the
   stream. If there is none and something was dropped, it raises `TailTooShort`.

## Usage

```python
import json

from velopt.serialization import TailBuffer, TailTooShort

tail = TailBuffer(1024)
for chunk in (b"data: {}\n\n" * 500, b'data: {"units"', b": 7}\n\n"):
    tail.feed(chunk)
assert json.loads(tail.after_last(b"data: ")) == {"units": 7}

try:
    tail.after_last(b"error: ")
except TailTooShort as error:
    print(error)
```

`total` counts all bytes fed, `tail` gives the kept bytes, and `complete` tells whether that is everything.

Run the example with `velopt demo serialization.tail_reader`.

## Benchmark

```bash
velopt bench serialization.tail_reader --quick
```

Compare the peak of memory and the reported number of kept bytes. Both readers must find the same trailer.

## Time complexity

O(n) for a stream of n bytes. Each byte is copied into the buffer and moved at most once on average.

## Space complexity

At most twice the size of the tail, whatever the length of the stream. The baseline holds all of it, and
twice of it while joining.

## Trade-offs

- For short streams, joining the chunks is simpler and as good.
- The size must be chosen. Too small, and the trailer is reported as unknown; then ask for it in
  another way or count yourself.
- If the whole body is kept anyway, for a retry or a log, search in that.

## Limitations

- It works on bytes. A tail may begin in the middle of a UTF-8 character or of a line.
- The marker must not occur inside the trailer, or the search finds that later place, exactly as in the
  whole stream.
- `TailTooShort` (a `LookupError`) means "not known". `None` means "surely not there". An empty marker or a
  size below 1 raises `ValueError`.
- One instance belongs to one stream and one thread or task. It never waits.

## Tests

`tests/serialization/tail_reader` cuts streams at every position and at random, compares each answer with
that of the whole stream, checks that an unknown answer is never a wrong one, and bounds the memory held.
