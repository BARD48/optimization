# Repeated block filter

`indexing.repeated_block_filter`

## Problem

Every page of a manual or a web site carries the same header, footer and menu. Cut into pieces and
stored, they are compared with every query, take places in the ranking, and are paid for again in
each later step.

## When to use it

- Pages of one source are stored for search, compared with each other or handed to a costly step.
- The sources come from many places, so a fixed list of lines to remove does not work.

## Approach

What stands on most pages of a source is not what a page is about. Count on how many pages each
line stands, and leave out the ones that are nearly everywhere. Keep the original pages, because a
wrong guess must be repairable.

## Baseline implementation

[baseline.py](baseline.py) hands every line on.

## Optimized implementation

[optimized.py](optimized.py):

1. Each line that is not blank is stripped of extra spacing and turned into a digest of 16 bytes.
2. For the first and last lines of a page, numbers are replaced by one sign first, so that a
   running page number does not make each footer unique.
3. The digests are counted, one count for each page they appear on.
4. Lines on at least `share` of the pages, and on `min_pages` at least, are marked. If they are all
   a page has, the page keeps them.
5. With `keep_once=True` each marked line stays on one page: on the page `keep_on`, if it has the
   line, and otherwise on the first page that has it. Without this the line is gone from an index
   of the filtered pages, also for somebody who searches for it. It is off by default.

## Usage

```python
from velopt.indexing import page_furniture

pages = [f"Garden guide\n{plant} needs sun.\nPage {n}" for n, plant in enumerate("ABCD", 1)]
found = page_furniture(pages)
assert found.text(1) == "B needs sun.\n"
assert found.furniture == (("Garden guide", 4), ("Page 1", 4))
assert found.originals[1] == pages[1]
```

| Argument | Meaning |
|---|---|
| `share` | on which share of the pages a line must stand; default 0.6 |
| `min_pages` | and on how many pages at least; default 4 |
| `number_lines` | how many lines at each end of a page are compared without their numbers; default 2 |
| `keep_once` | keep each removed line on one page; default no |
| `keep_on` | the page that should keep them, for example the title page; default: the first that has the line |

## Benchmark

```bash
velopt bench indexing.repeated_block_filter --quick
```

Both variants store the lines of the pages and answer the same queries by comparing every stored
line. The answers must be equal, and `lines_stored` shows what later steps are spared. The time
includes the filter itself.

## Time complexity

O(n) for n characters, one digest for each line. What follows has less to do in proportion to the
lines that were left out.

## Space complexity

One digest for each line that is not blank, while the function runs. The result refers to the
original pages and holds the numbers of the lines left out.

## Trade-offs

- The filter reads everything once and pays when the pages are used more than once afterwards.
- A sentence that really belongs to most pages, such as a warning, is left out as well. Look at
  `furniture`, and raise `share` if that matters.
- Headers that differ on left and right pages stand on half of the pages only; use a `share` below
  0.5 for such sources.
- A query for the words of the header no longer finds each page. If the title of the source should
  be found, store it once in a field of its own, or use `keep_once`.
- With `keep_once`, the page that keeps a line can move when pages are added, removed or changed.
  Store again every page whose filtered text differs from before, the one that lost the role too.

## Limitations

- Whole lines only. A header that shares its line with text is not recognised.
- **All pages of one call must come from one source**, and a source needs `min_pages` pages.
- Numbers at the ends of a page are compared as equal: a last table row such as "Total 12" can be
  taken for furniture if most pages end that way. `number_lines=0` prevents it.
- If pages are added later, the counts change; filter the source again from its originals.
- A page of which nothing but headings is left says little by itself. Keep the original text of
  such a page; the filter does not know what a heading is.
- `ValueError` for impossible settings. No state is kept, so threads may call it at the same time.

## Tests

`tests/indexing/repeated_block_filter` covers the borders of `share` and `min_pages`, repeats within
a page, running numbers and tables, pages without any text of their own, blank pages, line ends,
the one page that keeps a line, and that kept and removed lines together are the original.
