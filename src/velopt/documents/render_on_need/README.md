# Render only when needed

`documents.render_on_need`

## Problem

Scanned pages must become images before their text can be recognised. Because some pages need it,
all pages are rendered and sent through recognition, although most of them carry their text with
them.

## When to use it

- Documents from mixed sources: some written on a computer, some scanned.
- What follows the rendering (recognition, a vision model) is expensive as well: every page that is
  not rendered is spared that too.

## Approach

Read the text layer, which is cheap, and judge it by two counts. Render only the pages that fail.
In doubt, render: an unnecessary image costs time, a missing one costs the content.

## Baseline implementation

[baseline.py](baseline.py) returns text and image of every page.

## Optimized implementation

[optimized.py](optimized.py): `needs_image` is a pure function over the text. It asks for an image
if there is no text, if there are fewer than `min_characters` letters and digits (a page number is
not a text layer), or if too many signs are unreadable (control signs, private codes, replacement
signs), which is how a font without a proper mapping shows. It returns the decision and the reason.
`read_pages` applies it to a document and renders what is needed.

## Usage

```python
from velopt.bench.pdfs import make_pdf
from velopt.documents import needs_image, read_pages

data = make_pdf(["text", "scan"])  # or the bytes or the path of your own file
for page in read_pages(data):
    print(page.index, page.decision.reason, page.image and page.image.size)

print(needs_image("Page 7"))
```

## Benchmark

```bash
velopt bench documents.render_on_need --quick
```

Three pages of five are text, one is a scan, one a scan with only a page number on it. The texts
must be equal, the images that are made must be equal, and an image may be missing only on a page
that is nothing but text. The number of rendered pages is reported.

## Time complexity

O(characters) per page for the check, and O(pixels) only for the pages that fail it.

## Space complexity

One page at a time in both variants, if you consume the pages one at a time.

## Trade-offs

- For documents that are all scans, the check is spent for nothing; it is small beside a rendering.
- Higher limits render more pages and lose less. Lower limits do the opposite.

## Limitations

- **A picture on a page with enough text is not noticed.** If diagrams or photographs matter, render
  those pages as well, or see
  `documents.unexplained_ink`, which looks for what the text layer does not explain.
- The check says that text is there and readable, not that it is right. Many scans carry a text layer
  from an earlier recognition, with all its mistakes, and pass.
- Invisible joining signs count as unreadable. Text in scripts that use very many of them may be
  rendered although it is fine.
- A page whose text cannot be read is rendered; an error while rendering is raised.
- The document is open while you iterate. To stop early, call `close()` on the iterator.
- PDFium allows one thread at a time in the process. `needs_image` keeps no state and is safe in any
  thread.

## Tests

`tests/documents/render_on_need` checks both limits exactly, dots, page numbers, private codes and
missing text, texts in several scripts, that scans and stamped scans are always rendered, that the
images equal the baseline's, that a failing text layer leads to an image, and that handles close.
