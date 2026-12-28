# Text extracted once

`documents.text_once`

## Problem

Several steps look at the text of a document: is there any, which language is it, does it name a
date. Each step that extracts the text for itself makes the PDF library load and parse every page
again.

## When to use it

- More than one check, filter or index step reads the text of the same document.
- Several threads work on one document and need its text.

## Approach

Extract a page's text at the first question, keep the string, and give the same string to everyone.
Python strings cannot be changed, so sharing them is safe.

## Baseline implementation

[baseline.py](baseline.py) has the same interface and extracts at every access.

## Optimized implementation

[optimized.py](optimized.py): `DocumentText` behaves like a sequence of strings. The first access to
a page extracts it under a lock; later accesses take the string without one. Once the last page is
read, the document is closed, and only the strings stay.

## Usage

```python
from velopt.bench.pdfs import make_pdf
from velopt.documents import DocumentText

data = make_pdf(["text", "text", "scan"])  # or the bytes or the path of your own file
with DocumentText(data) as text:
    empty = [number for number, page in enumerate(text) if not page]
    words = sum(len(page.split()) for page in text)
print(empty, words > 0, text.extractions)
```

## Benchmark

```bash
velopt bench documents.text_once --quick
```

Four small checks run over each document. Their answers must be equal; the number of extractions is
reported beside the time.

## Time complexity

O(pages) extractions instead of O(pages × checks).

## Space complexity

O(text) for as long as the object lives. The baseline keeps nothing.

## Trade-offs

- With a single check there is nothing to share, and the text is held a little longer.
- For very long documents of which each page is needed once, read page by page and keep nothing.

## Limitations

- After `close()`, a page that was never read raises `ValueError`; pages read before stay readable.
- The file must not change while the document is open. A change is not noticed.
- Extraction is serialised by a lock. **PDFium allows one thread at a time in the whole process**: if
  other code uses it meanwhile, pass a `lock` that both take.
- An error during extraction is raised to the caller and not remembered: the next access tries again.
- Password-protected files need `password`; damaged ones raise `PdfiumError` when opened.

## Tests

`tests/documents/text_once` compares every page with a fresh extraction, counts extractions with
one and with many threads, and covers closing early and late, failing pages, indexes from both
ends, and that no handle stays open.
