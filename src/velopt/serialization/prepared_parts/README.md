# Joining prepared members into a JSON document

`serialization.prepared_parts`

## Problem

A document carries a file as base64: a few short members and one of many megabytes. The serializer
inspects every character of it for escapes and copies it into the document, and `encode` copies the
document again. For a moment, several full copies are in memory.

## When to use it

- One or a few members are large and consist of safe characters: base64, hexadecimal, digits.
- The document goes out as bytes, to a socket or a file.
- The same large member is sent several times, so that its check pays more than once.

## Approach

Let the serializer write the small parts, with a random word where a large member belongs. Split the
text at that word and join the pieces and the large members once, as bytes.

## Baseline implementation

[baseline.py](baseline.py) gives every member to `json.dumps` as a string and encodes the result.

## Optimized implementation

[optimized.py](optimized.py):

1. `Prepared(data)` checks, in one pass in C, that no byte needs escaping. If one does, it raises
   instead of producing a broken document.
2. `join_document` calls `json.dumps` with a `default` hook. For each `Prepared`, the hook returns a
   random word and notes the data.
3. The text is split at the quoted word. If the number of pieces is not what it must be, the document
   itself held that word, and another word is taken.
4. The pieces are encoded and joined with the large members, which are copied once.

## Usage

```python
import base64
import json

from velopt.serialization import Prepared, join_document

content = Prepared(base64.b64encode(b"any bytes \x00\xff"))
body = join_document({"name": "a.bin", "data": content}, separators=(",", ":"))
assert json.loads(body)["data"] == content.data.decode()

try:
    Prepared("two\nlines")
except ValueError as error:
    print(error)  # an ordinary str would be escaped; a prepared one must not need it
```

`join_document` takes the options of `json.dumps` and gives the same bytes.

Run the example with `velopt demo serialization.prepared_parts`.

## Benchmark

```bash
velopt bench serialization.prepared_parts --quick
```

Both variants start from base64 bytes and must produce identical documents. The check in `Prepared` is
part of the measured time. The data set `tiny` shows members that are too small for this.

## Time complexity

O(n) for both. The baseline handles each character of the large member in several steps; this checks it
once and copies it once.

## Space complexity

The large member and the finished document. The baseline adds the member as text and the document as text.

## Trade-offs

- For members of a few hundred bytes, the random word, the hook and the split cost more than they save.
- If the receiver accepts a stream, sending the pieces one after the other needs no joined document at
  all; `io.streamed_member` does that for one member that comes from a file.
- If you control the format, sending binary data outside JSON beats any way of writing base64.

## Limitations

- `Prepared` accepts printable ASCII without `"` and `\`. Everything else raises `ValueError`.
- It checks that the content is safe to write, not that it is valid base64.
- A `Prepared` can be a value, not a name in an object.
- Errors are those of `json.dumps`. There is no partial result.
- `Prepared` never changes after it is built, and `join_document` shares no state: both can be used from
  several threads. Neither waits.

## Tests

`tests/serialization/prepared_parts` compares the bytes with `json.dumps` under many options and random
documents, tries every single byte and character as content, and covers repeated members, a document that
holds the stand-in word, a `default` hook and errors.
