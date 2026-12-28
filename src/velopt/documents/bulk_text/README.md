# Page text in one call

`documents.bulk_text`

## Problem

A PDF library exposes its characters one by one. A loop that collects them makes one call from
Python into C for each character, thousands for a page of text.

## When to use it

- You want the plain text of whole pages: for search, for an index, for a check.

## Approach

Ask for the whole range at once and decode it in one step.

## Baseline implementation

[baseline.py](baseline.py) counts the characters and fetches each with its own call.

## Optimized implementation

[optimized.py](optimized.py) loads the page's text layer, asks for the full range, and closes the
text handle again, also when something fails. The library marks a hyphen at a line end differently
in its two calls; the mark is translated, so that both ways give the same string.

## Usage

```python
import pypdfium2 as pdfium

from velopt.bench.pdfs import Page, make_pdf
from velopt.documents import page_text

data = make_pdf([Page(lines=["First line", "Second line"])])  # or your own file
with pdfium.PdfDocument(data) as document:
    print(page_text(document[0]).splitlines())
```

## Benchmark

```bash
velopt bench documents.bulk_text --quick
```

The text of every page is read both ways and must be equal. Opening the document is not timed;
loading each page and its text layer is part of both variants.

## Time complexity

O(characters) both ways. The baseline makes one library call per character, this one a fixed number
per page.

## Space complexity

O(characters): a buffer of two bytes per character, then the string.

## Trade-offs

- Loading the text layer costs the same as before, and on ordinary pages it is a large part of the
  whole. The gain is limited to the reading itself.
- If you need the position, font or size of each character, you need the calls per character.

## Limitations

- Characters outside the Basic Multilingual Plane (such as emoji) are not reliable in the
  library's range call. If they matter, use `get_text_bounded` of the text page.
- A word divided by a hyphen at a line end comes back in one piece with `\x02` in the middle:
  `text.replace("\x02", "")` gives the word.
- The order is that of the page's drawing commands. Columns and tables are not arranged.
- A scanned page has no text layer and gives `""`. See `documents.render_on_need`.
- PDFium allows one thread at a time in the process; put a lock around it if you use threads.

## Tests

`tests/documents/bulk_text` compares with the loop and with the text the file was made from: ASCII,
accents and typographic signs, brackets and backslashes, line ends, an empty page, a scan, and
checks that the text handle is closed after an error and that the number of calls does not grow
with the text.
