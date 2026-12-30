# Make small streamed bodies repeatable

`io.replayable_body`

## Problem

A request body comes from a generator or another stream. The connection breaks, and the retry has
nothing to send: the beginning of the stream is gone. In the worst case the retry sends the rest,
and the server accepts half a body.

## When to use it

- Requests are retried, or follow a redirect that repeats the body.
- Bodies come from streams, and most of them are small.

## Approach

Read ahead up to a limit. A body that ends within it is held, and can be sent as often as needed.
A larger one is streamed, and says that it can be sent only once.

## Baseline implementation

[baseline.py](baseline.py) passes the stream on. For a second attempt the caller has to produce it
again.

## Optimized implementation

[optimized.py](optimized.py), `ReplayableBody`:

1. On creation, reads until the source ends or more than `limit` bytes are there. Exactly `limit`
   bytes are held, `limit + 1` are not.
2. `replayable` and `length` then say what is possible. A known length also spares the chunked
   encoding.
3. Every `iter()` over a held body starts at its first byte.
4. A larger body sends the part that was read ahead, lets go of it, and passes the rest through.
   A second `iter()` raises `BodyNotReplayable` at once, before a byte is sent.

## Usage

```python
from velopt.io import ReplayableBody


def attempt(body, number):
    data = b"".join(body)
    if number == 1:
        raise ConnectionResetError
    return data


body = ReplayableBody((b"part %d;" % n for n in range(3)), limit=1_000_000)
for number in (1, 2):
    try:
        print(number, attempt(body, number))
    except ConnectionResetError:
        if not body.replayable:
            raise
        print(number, "failed, sending again")
```

`source` is an iterable of `bytes`, or a file or other object with `read(size)`.

## Benchmark

```bash
velopt bench io.replayable_body --quick
```

Uploads of mixed sizes, half of which break off once. All must arrive complete. The number of
times a source had to be produced is reported.

## Time complexity

O(n) to hold, and nothing for a retry. Without holding, each retry produces the content again.

## Space complexity

At most `limit` bytes plus one piece per body.

## Trade-offs

- Nothing is sent before `limit` bytes or the end have arrived. For a slow live stream this delays
  the first byte: use a small limit.
- If the content is already in memory as `bytes`, or in a file that can be opened again, it is
  repeatable without help.
- Many requests at the same time hold up to `limit` bytes each.

## Limitations

- It makes a body repeatable, not a request. Whether a request may be sent twice depends on its
  method and the server.
- Bodies above the limit are not saved to disk. If they must be repeatable, use a temporary file.
- `BodyNotReplayable` for a second start of a streamed body, also if the first stopped early.
  Errors of the source are passed on and close it. `ValueError` for a negative limit.
- The source is closed when it is used up. Use `with` or `close()` for a body that may never be
  sent.
- A held body may be read by several threads; a streamed one has a single reader. The source is a
  plain iterable, not an async one.

## Tests

`tests/io/replayable_body` covers the limit at n and n + 1, equal bytes for random pieces, files,
early stops, errors in the source, closing, and what is still held while a large body is sent.
