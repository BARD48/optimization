# One opening for all attempts

`documents.open_once`

## Problem

A page is rendered and recognised, the recognition fails because the letters are too small, and the
step is tried again at a higher resolution. If the retry wraps the whole step, each attempt opens
the file, reads its tables, loads the page and decodes its pictures again, although only the
rendering differs.

## When to use it

- An image may be refused by what comes next, and another resolution can help.
- Documents that are expensive to open or load: many pages, large pictures, a slow disk.

## Approach

Put the attempts inside the open document. The page stays loaded, and each attempt only renders.

## Baseline implementation

[baseline.py](baseline.py) opens the document, loads the page and closes both in every attempt.

## Optimized implementation

[optimized.py](optimized.py): `render_with_retry` opens document and page once and goes through the
given scales. Your function receives each image and either returns a result or raises `TryAgain`.
The number of scales is the limit of attempts. After the last one its error is raised, and in every
case page and document are closed.

## Usage

```python
from velopt.bench.pdfs import make_pdf
from velopt.documents import TryAgain, render_with_retry


def recognise(image):
    if image.width < 1000:
        raise TryAgain("too small")
    return f"read at {image.width} x {image.height}"


data = make_pdf(["scan"])  # or the bytes or the path of your own file
print(render_with_retry(data, 0, recognise, scales=(1.0, 2.0)))
```

`retry_on` names other errors that also ask for the next attempt, such as a time-out of your
recogniser.

## Benchmark

```bash
velopt bench documents.open_once --quick
```

Two pages of a document are accepted at their third resolution. The accepted images must be equal.
The number of times a document was opened is reported beside the time.

## Time complexity

One opening and one loading instead of one for each attempt. The renderings stay.

## Space complexity

The open document stays in memory for all attempts, also while your function works.

## Trade-offs

- If the first attempt nearly always succeeds, both ways do the same work.
- The document stays open while `use` runs. If that takes minutes, as with a remote service, and
  many documents are under way, closing early and opening again may be the better bargain.
- For small documents most of the time is the rendering, and little is saved.

## Limitations

- There is no pause between attempts. It suits "render it larger", not "the service is overloaded";
  waiting belongs into `use` or around it.
- An error that is not in `retry_on` ends the attempts at once.
- `IndexError` for a page that does not exist, `ValueError` for no scale or one that is not above 0.
- PDFium allows one thread at a time in the whole process: `use` must not render elsewhere.

## Tests

`tests/documents/open_once` counts openings, page loadings and closings for success at each
attempt, for refusal at all of them, and for other errors, compares the images with the baseline's,
and checks the limits.
