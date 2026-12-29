# Stream a large member into a request

`io.streamed_member`

## Problem

A request body carries a large file, as base64 in JSON or as a part of a form. Built whole, the
file is in memory several times at once: as read, encoded, joined into the document and encoded to
bytes.

## When to use it

- One member of a request is large and comes from a file or another source that can be read again.
- Its size is known before it is read.
- The HTTP client accepts an iterable body.

## Approach

Build only the envelope. Send the head, then the member in pieces that are read and encoded when
they are asked for, then the tail. The total length follows from the source's size.

## Baseline implementation

[baseline.py](baseline.py) reads the content, encodes it and builds the body whole.

## Optimized implementation

[optimized.py](optimized.py):

1. For JSON, `json.dumps` writes a random mark where `Member` stands. The mark must be there exactly
   once; the text is split there.
2. For a form, head and tail are written around the file part. The boundary is random, must not
   occur in the fields, and the content is watched for it while it is sent.
3. The length is `head + member + tail`, the member being `4 * ceil(size / 3)` as base64.
4. Pieces for base64 are a multiple of 3 bytes, so only the last one is padded.
5. A source that is shorter or longer than declared raises `SourceSizeError` before the body is
   complete.
6. Each iteration opens the source anew, so a retry sends the same bytes.

`serialization.prepared_parts` joins the whole body in memory, which suits bodies that are small
enough for that. `io.replayable_body` makes a stream repeatable by holding it, and `io.chunked_copy`
brings an incoming upload to a file that can be the source here.

## Usage

```python
from velopt.io import Member, Source, base64_body, multipart_body

source = Source.from_bytes(b"any bytes \x00\xff")  # or Source.from_path(path)
body = base64_body({"model": "reader", "file": Member("data:text/plain;base64,")}, source)
assert len(b"".join(body)) == body.length

form = multipart_body([("language", "en")], source, name="file", filename="a.bin")
print(form.headers)
```

Pass `body` and `body.headers` to the client, for example
`connection.request("POST", path, body=body, headers=body.headers)` with `http.client`.

Run the example with `velopt demo io.streamed_member`.

## Benchmark

```bash
velopt bench io.streamed_member --quick
```

A file is turned into a JSON body whose bytes go into a hash; length and digest must be equal. Read
the Python peak. `tiny` shows a member for which this is not worth it.

## Time complexity

O(n) for both.

## Space complexity

The envelope and about one block, raw and encoded. The baseline needs several times the content.

## Trade-offs

- The source is read while the request is sent: a slow disk slows the send, and each retry reads and
  encodes again.
- For small members, building the body whole is simpler and as good.
- A client that wants one `bytes` object, for example to sign the body, cannot use this without
  reading the body an extra time.
- Sending the file as it is, outside JSON, is smaller than base64 where the receiver allows it.

## Limitations

- One large member for each body.
- The size is that of `Source`. A file that changes without changing its size gives other bytes on
  the next attempt.
- When `SourceSizeError` or the boundary's `ValueError` is raised, the head and part of the member
  have been sent. Drop the connection; the receiver got fewer bytes than declared.
- To tell that a source is not longer, one more byte is read. A source that never ends after its
  content, such as an open socket, blocks there.
- The client must send `Content-Length`; `http.client` uses chunked transfer without it.
- A consumer that stops early should close the iterator (`contextlib.closing`, or `aclosing` with
  `async for`); otherwise the source is closed when the iterator is collected.
- With `async for`, each piece is read and encoded in the loop's default thread pool. A source must
  allow use from different threads, though never at the same time.
- A body can be iterated by several consumers at once if `open` gives each its own stream.

## Tests

`tests/io/streamed_member` compares the bytes and the declared length with bodies built whole, over
sizes, block sizes and short reads; reads the form with the standard parser; sends to a local server
with `http.client`, also twice; and covers wrong sizes, the boundary, closing and cancellation.
