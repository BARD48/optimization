# Pages through a window

`documents.page_window`

## Problem

A program renders all pages of a document into a list and then works through it. A rendered page is
many megabytes, so a long document fills the memory before the first page is used, and the first
result comes only after the last page is rendered.

## When to use it

- Documents of unknown length are rendered to be encoded, uploaded or recognised page by page.
- The work may stop early: a limit, an error, a user who leaves.

## Approach

One thread owns the document and renders ahead, but only into the free places of a small window.
Asking for the next page gives the place of the last one back.

## Baseline implementation

[baseline.py](baseline.py) renders all pages into a list.

## Optimized implementation

[optimized.py](optimized.py):

1. The first request starts a thread that opens the document. No other thread touches it.
2. The thread takes a place, renders one page to RGB, closes the page and queues the image.
3. The consumer receives the pages in order. When it asks for the next, the last image is released
   and its place becomes free.
4. However the iteration ends, the thread is stopped and joined, and the document is closed.

## Usage

```python
from contextlib import closing

from velopt.bench.pdfs import make_pdf
from velopt.documents import iter_pages

data = make_pdf(["text", "scan", "mixed"])  # or the bytes or the path of your own file
with closing(iter_pages(data, scale=2.0, window=2)) as pages:
    for page in pages:
        print(page.index, page.width, page.height, len(page.pixels))
```

`page.pixels` is a view of the rows in RGB, ready for `imaging.direct_png`. `window` counts the
page you hold: 1 renders only on demand, 2 renders the next page while you work on this one.

## Benchmark

```bash
velopt bench documents.page_window --quick
```

Every page is compressed, once from a finished list and once through windows of 1 and 3. The
results must be equal. The figure to read is the peak number of images alive, which the images
report themselves when they are created and freed.

## Time complexity

The same rendering work. With a window of 2 or more, rendering and consuming overlap if the
consumer releases the interpreter lock, as compression and network calls do.

## Space complexity

O(window) images instead of O(pages).

## Trade-offs

- For documents of one or two pages the thread costs more than it brings.
- A window larger than the consumer can use only holds memory. Two or three is usually enough,
  because PDFium renders one page at a time anyway.
- If you need all pages at once, there is nothing to save.

## Limitations

- **The pixels are released when the next page is asked for.** `page.pixels` then raises
  `ValueError`. Copy what must live longer; a view you took yourself keeps the memory alive.
- **PDFium must not be used by two threads at once.** All calls here take `PDFIUM_LOCK`,
  importable from `velopt.documents`. Other PDFium code in the process must take the same lock, or
  you pass a `lock` of your own that covers both.
- An error comes in its place, after the pages before it. Errors while opening come with the first
  page.
- To end early, call `close()`, or use `contextlib.closing` as above. It waits for the page being
  rendered, which cannot be interrupted.
- One iterator serves one consumer thread. Form fields are not drawn.

## Tests

`tests/documents/page_window` compares all window sizes with the baseline, counts the images alive,
holds the consumer still to prove how far the thread runs ahead, and covers early ends at every
page, errors while opening and rendering, released pages, two iterators at once, and leftover
threads and document handles.
