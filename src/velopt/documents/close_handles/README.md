# Pages and documents closed on time

`documents.close_handles`

## Problem

A page object of a PDF library is tiny for Python and large outside of it: fonts, decoded images
and parsed content live in the library's own memory. If closing is left to the garbage collector, a
list of pages, a kept exception or a reference cycle holds on to all of it, and the collector does
not know that there is a reason to hurry.

## When to use it

- Long-running services that open many documents.
- Any code in which pages are kept in lists, passed around, or worked on in `try` blocks.
- Files that must be deleted or replaced afterwards: an open document can keep its file locked.

## Approach

Give every page and every document a `with` block, close pages before their document, and make use
after closing a clear error.

## Baseline implementation

[baseline.py](baseline.py) opens the document and lists its pages, and closes nothing. All pages
stay open until the list is gone.

## Optimized implementation

[optimized.py](optimized.py): `open_document` returns an `OpenDocument`, `page(index)` an
`OpenPage`. Both end with their block, also when an error leaves it. A document closes the pages
that are still open, last opened first, and then itself. `native` gives the library's own object,
with everything it can do, or raises `HandleClosed`. `open_handles` counts what is open now.

## Usage

```python
from velopt.bench.pdfs import make_pdf
from velopt.documents import open_document

data = make_pdf(["text", "scan"])  # or the bytes or the path of your own file
with open_document(data) as document:
    for index in range(len(document)):
        with document.page(index) as page:
            print(index, page.native.get_size(), document.open_handles)
print(document.open_handles)  # 0
```

## Benchmark

```bash
velopt bench documents.close_handles --quick
```

Every page is rendered small and reduced to a checksum, which must be equal. The figure to read is
the number of pages open at once. The memory behind them belongs to the library and is invisible to
Python's own counters; add `--isolate` to see it in the peak of the process.

## Time complexity

The same work. Closing is O(1) per page either way; it only happens earlier.

## Space complexity

The native memory of one page instead of that of all pages.

## Trade-offs

- A page that is needed again has to be loaded again. If you return to the same few pages, keep
  their blocks open around the whole work.
- In a short script that opens one file and ends, the collector does well enough.

## Limitations

- An object taken from `native` before, such as a text page, is closed with its page and must not
  be used afterwards. Copy the text or the pixels.
- `HandleClosed` is a `ValueError`. `page` raises `IndexError` beyond the last page; negative
  indexes are not accepted.
- Pages opened with `document.native[...]` are not counted. The library closes them with the
  document.
- PDFium allows one thread at a time in the whole process; these objects have no lock.

## Tests

`tests/documents/close_handles` records the calls that open and close handles inside the library and
checks their order for normal ends, errors, pages left open and closing twice, that use after
closing raises, the count at each step, that damaged files leave nothing open, and that a file can
be deleted afterwards.
