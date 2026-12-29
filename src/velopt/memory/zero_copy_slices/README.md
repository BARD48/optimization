# Zero-copy slices

`memory.zero_copy_slices`

## Problem

`data[a:b]` of a `bytes` object copies. A parser that cuts a message out of a buffer, then a field
out of the message, then a part out of the field copies the same bytes three times, and holds the
copies next to the original.

## When to use it

- A large buffer is cut into pieces that are hashed, written, sent, decoded or joined.
- Nested formats: frames that hold frames.

## Approach

Give out `memoryview` slices. A slice is a small object that points into the memory you already
have. Most consumers of bytes take it: files, sockets, `hashlib`, `zlib`, `struct`,
`int.from_bytes`, `b"".join`, `str(view, "utf-8")`.

## Baseline implementation

[baseline.py](baseline.py) does the same walk with slices of `bytes`.

## Optimized implementation

[optimized.py](optimized.py):

- `iter_views(data, size)` yields consecutive windows; the last one may be shorter.
- `iter_frames(data)` yields the bodies of length-prefixed frames. When the buffer ends inside a
  frame it raises `IncompleteFrame` after the complete ones, with the `offset` of the unfinished
  frame and the number of `missing` bytes, so a stream reader knows what to keep.

## Usage

```python
from velopt.memory import IncompleteFrame, iter_frames

received = b"\x00\x00\x00\x05hello" + b"\x00\x00\x00\x09cut"
try:
    for body in iter_frames(received):
        print(str(body, "utf-8"))
except IncompleteFrame as cut:
    rest = received[cut.offset :]  # prepend this to the next read
    print(cut.missing, "bytes to come")
```

| Argument | Meaning |
|---|---|
| `prefix` | bytes of the length in front of a frame, big-endian; default 4 |
| `max_frame` | refuse a longer frame with `ValueError`, before anybody waits for its bytes |

Run the example with `velopt demo memory.zero_copy_slices`.

## Benchmark

```bash
velopt bench memory.zero_copy_slices --quick
```

Messages with three inner frames are taken apart, and the bodies of the wanted ones are packed
anew. The packed results are compared.

## Time complexity

O(number of pieces). With `bytes` slices it is O(bytes) for every level of nesting.

## Space complexity

A fixed-size view object for each piece, instead of a copy of it.

## Trade-offs

- For pieces of a few dozen bytes a copy is as quick as a view, and `bytes` is easier to handle.
- **A view keeps the whole buffer alive.** If you store a short field for long, store
  `bytes(view)`, or a small value will hold a large buffer.
- A parser that reads from bytes also saves the decoded copy of a text, which is large for content
  outside ASCII. The standard `json.loads(bytes)` does not: it decodes the whole input to `str`
  first.
- A view has no `split`, `find`, `startswith` or `decode`. Use `str(view, "utf-8")`, compare a
  slice, or convert a small part to `bytes`.

## Limitations

- While a view exists, a `bytearray` cannot be resized (`BufferError`), and writing into it changes
  what the view shows. Finish with the views before you refill a receive buffer.
- `IncompleteFrame` is a `ValueError`. A length above `max_frame` raises a plain `ValueError`; the
  stream cannot be continued after it.
- Lengths are big-endian and count the body only.
- Reading views from several threads is safe as long as nobody changes the buffer.

## Tests

`tests/memory/zero_copy_slices` compares both implementations on random frames, cuts a stream at
every byte, and covers empty frames, limits, nested frames and views of writable buffers.
