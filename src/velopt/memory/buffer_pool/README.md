# Buffer pool

`memory.buffer_pool`

## Problem

Reading, hashing or compressing in blocks needs a scratch buffer. A new one for every operation
means asking the system for memory, clearing it, touching every page for the first time and giving
it all back, although the next operation needs the same again.

## When to use it

- Many operations need a buffer of some hundreds of kilobytes or more for a short time.
- The work can write into a given buffer: `readinto`, `recv_into`, `pack_into`, slices.

## Approach

Keep a few buffers after use. Round sizes up to powers of two so that similar requests share a
buffer, and bound what is kept by count and by bytes.

## Baseline implementation

[baseline.py](baseline.py) makes a new `bytearray` each time.

## Optimized implementation

[optimized.py](optimized.py):

1. `take(size)` picks the most recently used idle buffer of the right size class, or makes one.
2. It lends a `memoryview` of exactly `size` bytes.
3. When the block ends, normally or by an exception, the view is released and the buffer goes back.
   There is no "return" call, so a buffer cannot be returned twice.
4. Before it goes back, the pool checks that no slice of it is still alive. If one is, the buffer
   is given up: a forgotten slice can never show or change the next user's data.
5. Above the bounds, the buffer that has been idle longest is dropped.

## Usage

```python
import io
from velopt.memory import BufferPool

pool = BufferPool(max_idle=4, max_idle_bytes=32 << 20)

with pool.take(65536) as view:
    size = io.BytesIO(b"some data").readinto(view)
    print(bytes(view[:size]))
```

| Argument | Meaning |
|---|---|
| `smallest`, `largest` | size classes kept, rounded up to powers of two; larger requests are served but not kept |
| `max_idle`, `max_idle_bytes` | how many buffers and bytes wait for the next user |
| `zero` | clear a reused buffer before it is lent |

Run the example with `velopt demo memory.buffer_pool`.

## Benchmark

```bash
velopt bench memory.buffer_pool --quick
```

Blocks of random size are read into a buffer; both ends of each block are kept and compared.
Copying the data into the buffer is part of the time in every variant.

## Time complexity

Taking and returning cost O(`max_idle`), a handful of comparisons, whatever the size. A new buffer
costs O(size), and so does `zero=True`.

## Space complexity

At most `max_idle` buffers and `max_idle_bytes` while idle. A buffer in use can be almost twice the
requested size, because of the rounding.

## Trade-offs

- For small buffers the allocator is already quick, and the pool's lock and bookkeeping cost more
  than they save: the small data set of the benchmark shows it. The pool pays where the allocator
  goes back to the system for every buffer, which is from some hundreds of kilobytes on.
- Idle buffers are memory that nobody uses. Keep the bounds near what runs at the same time.
- If one loop uses one buffer, a local `bytearray` made before the loop is simpler and as good.

## Limitations

- A reused buffer holds old data after the part you wrote. Read only what you filled, or use
  `zero=True`. `zero` clears on taking, so idle memory still holds the last user's bytes.
- The pool does not limit buffers in use and never blocks. Use a semaphore for that.
- The view is unusable after its block (`ValueError`). A slice you kept stays readable, but costs
  the pool that buffer.
- A negative size or bound raises `ValueError`.
- Safe between threads, and in async code as long as the `with` block may span the `await`.

## Tests

`tests/memory/buffer_pool` covers sizes around the class borders, both bounds, oversize requests,
exceptions, kept slices, clearing, and threads that hold buffers at the same time.
