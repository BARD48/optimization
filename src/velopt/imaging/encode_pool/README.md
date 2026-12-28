# Bounded encoder pool

`imaging.encode_pool`

## Problem

One thread renders pages and encodes them. While it encodes, nothing is rendered. Handing the pages
to a thread pool solves that and creates a new problem: the renderer runs ahead, and raw pages,
each many times the size of its file, pile up in the queue.

## When to use it

- One producer that has to stay in one thread (many renderers do) and an encoder that releases the
  interpreter lock while it works.
- Documents with many pages, or many documents at once, on a machine with several cores.

## Approach

Take a slot before the next image is produced, and give it back when its result is handed over. The
number of slots is then the largest number of raw images there can be.

## Baseline implementation

[baseline.py](baseline.py) has both usual ways: encoding inline, and `Executor.map`, which reads all
images before the first result is taken.

## Optimized implementation

[optimized.py](optimized.py): `BoundedEncoder.encode_all` pulls images from an iterator, in the
caller's thread, while fewer than `limit` are under way. It yields the oldest result and pulls
again. Results therefore keep the order of the images. A worker receives the only reference to an
image, so the image is freed as soon as it is encoded.

## Usage

```python
import zlib

from velopt.imaging import BoundedEncoder


def pages():
    for number in range(10):
        yield bytes([number]) * 100_000  # stands for a rendered page


with BoundedEncoder(zlib.compress, workers=3, limit=4) as encoder:
    sizes = [len(data) for data in encoder.encode_all(pages())]
print(sizes, encoder.peak_images)
```

## Benchmark

```bash
velopt bench imaging.encode_pool --quick
```

It encodes a run of pages inline, with a pool that has no limit, and with the bounded pool. The
files must be byte for byte the same and in the same order. Besides the time it reports how many
raw pages were alive at once, counted by the pages themselves as they are created and freed.

## Time complexity

The work is the same as inline. The time goes towards the larger of producing all images and
encoding all images divided by the number of workers.

## Space complexity

At most `limit` raw images, plus at most `limit` finished results that wait for their turn.

## Trade-offs

- For a handful of small images the threads cost more than they save.
- If `encode` holds the interpreter lock (pure Python, or very many tiny calls into zlib), more
  threads bring nothing.
- One slow image holds up the ones behind it: their results wait, and no new image is pulled once
  the limit is reached. A larger limit evens this out and costs memory.
- When every core is already busy with other requests, inline encoding is as good.

## Limitations

- `encode` must be safe to call from several threads. The images are produced in the caller's
  thread, never in a worker.
- An error in `encode` or in the producer is raised in its place in the order; the results before it
  are delivered first. What is queued is then cancelled, and encodings under way are waited for: a
  running one cannot be interrupted.
- The limit holds for each `encode_all` call. Calls from several threads share the workers, and each
  has its own limit.
- A producer that keeps a reference to its last image keeps one image more alive.
- `close()`, or leaving the `with` block, ends the threads; afterwards `encode_all` raises
  `RuntimeError`.

## Tests

`tests/imaging/encode_pool` compares the files with inline encoding, holds workers back with events
to prove that the producer is not asked beyond the limit, counts live images, and covers errors in
encoder and producer, early ends, reuse after an error, several callers, closing and leftover
threads.
