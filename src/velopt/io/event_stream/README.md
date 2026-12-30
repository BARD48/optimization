# Parse server-sent events across chunk borders

`io.event_stream`

## Problem

A stream of events (`text/event-stream`) arrives in chunks that end wherever the network cut them.
Code that splits each chunk at blank lines works in every test on one machine, and in the field it
loses an event now and then, delivers half of one, or shows `�` where a letter was cut in two.

## When to use it

- You read server-sent events, for example the streamed answer of a service, from an HTTP client
  that hands out raw chunks.
- A proxy or TLS layer sits in between, so that chunks are not what the server wrote.

## Approach

Keep three things from one chunk to the next: the bytes of an unfinished letter, the unfinished
line, and the fields of the unfinished event.

## Baseline implementation

[baseline.py](baseline.py) decodes each chunk and splits it into events. It is right only while no
chunk ends inside an event.

## Optimized implementation

[optimized.py](optimized.py), `EventStreamParser`:

1. An incremental UTF-8 decoder holds back the first bytes of a cut letter.
2. Lines end with CRLF, CR or LF. A chunk that ends with CR completes its line at once; if the
   next one starts with LF, that LF belongs to the same line end and is skipped.
3. The pieces of an unfinished line are kept in a list and joined once, so a long line in many
   small chunks costs no repeated copying.
4. A blank line completes the event, and `feed` returns it from that very call.
5. Comments, several `data` lines, `event`, `id` and `retry` are treated as the HTML standard says.
6. An unfinished event cannot grow beyond `max_characters`.

## Usage

```python
from velopt.io import EventStreamParser

parser = EventStreamParser()
for chunk in (b"data: first\n\ndata: sec", b"ond\nid: 2\n", b"\n"):
    for event in parser.feed(chunk):
        print(event)
print(parser.last_id)
```

## Benchmark

```bash
velopt bench io.event_stream --quick
```

A stream is read in chunks that end with an event, where both variants must return the same, and
again in chunks of 1000 bytes, where the lost and damaged events are counted.

## Time complexity

O(bytes), for any way to cut the stream.

## Space complexity

The unfinished event, at most `max_characters`.

## Trade-offs

- It is about being right, not about speed. If a library in use already parses the stream, use it.
- When every message is known to arrive whole, for example over a WebSocket, there is nothing to
  keep.

## Limitations

- What remains when the stream ends is dropped, as the standard asks: an event counts only with
  its blank line.
- It does not connect or reconnect. `last_id` and `retry` are there for the code that does.
- Bytes that are not UTF-8 become `�`. `retry` with more than nine digits is ignored.
- `EventTooLarge` (a `ValueError`) when an event or a single line is longer than `max_characters`;
  its `events` are those completed before it in the same chunk. The parser is of no use afterwards.
- One parser per stream. Not safe for threads; it never waits, so it fits sync and async code.

## Tests

`tests/io/event_stream` feeds streams cut at every position, byte by byte and at random, with all
three line ends, and covers the examples of the standard, comments, ids, `retry`, a byte order
mark and the limit.
