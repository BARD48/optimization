# Remember where the next closer is

`serialization.remembered_closer`

## Problem

A parser that goes from left to right searches forward for the closing mark at every opening mark.
When many openers have no closer, each of them reads the rest of the text: the work is quadratic. A
view that parses a growing text again at each update pays this again and again.

## When to use it

- A scanner of your own looks ahead for a closing mark: inline markup, quotes, tags, placeholders.
- The text is not under your control, or grows while it is shown, so that unclosed marks are normal.

## Approach

For each kind of closer keep the position found last. It stays the answer while the scan has not
passed it, and "none left" stays true for good. The scan and the cursors only move forward.

## Baseline implementation

[baseline.py](baseline.py) searches for the closer at every opener.

## Optimized implementation

[optimized.py](optimized.py):

1. `Cursor` keeps the answer of a forward search and asks again only when the point has passed it.
   It refuses to go back.
2. `scan_markup` has one closer cursor for each pair.
3. A cursor means "the first closer at or after here". A rule that is a fact about the closer's
   position belongs into the search: here, the closer is not escaped, and for a `tight` pair does
   not follow whitespace. Least content is the point the cursor is asked for.
4. A rule that depends on where the content begins does not fit. "No line break inside"
   (`one_line`) therefore has a second cursor, for the next line break.

A regular expression cannot go quadratic in the same visible way, but it can in others; see
`reliability.regex_guard`. For repair loops that start over, see `indexing.forward_replace`.

## Usage

```python
from velopt.serialization import Pair, scan_markup

for span in scan_markup("plain **strong** and `code"):
    print(span.kind, repr(span.text))

print(scan_markup("say <<this>>", [Pair("quote", "<<", ">>")]))
```

| Argument | Meaning |
|---|---|
| `text` | the text to split |
| `pairs` | `Pair(name, opener, closer, tight=False, one_line=False)`, tried in this order |

Run the example with `velopt demo serialization.remembered_closer`.

## Benchmark

```bash
velopt bench serialization.remembered_closer --quick
```

The spans must be equal. Three data sets consist of openers that are never closed. The data set
`closed` is ordinary text: every closer is near, and the cursors only add their own cost.

## Time complexity

O(length × pairs). Searching anew is O(openers × length) in the worst case.

## Space complexity

The spans, and one cursor or two for each pair.

## Trade-offs

- With closers near their openers there is nothing to gain, and a little to pay.
- The search itself is fast C code. The quadratic cost shows only when the text is long.
- Each parse becomes linear. Parsing a growing text again at every update still reads all of it
  every time; to avoid that, keep the finished blocks and parse only the last one.

## Limitations

- The scanner is a demonstration of the cursor, not a markup language: no nesting, and content is
  not scanned again.
- A closer that depends on its opener, such as a fence that must be as long as the one that opened
  it, needs a cursor for each length, or a list of positions.
- A cursor is valid for one text and one forward scan. Two pairs do not share one, even with the
  same closer: their openers differ in length, so the points asked for could go back.
- `ValueError` for an empty mark, a backslash in a mark, the name `text`, and a cursor that is asked
  to go back.
- `scan_markup` shares no state and is safe in any thread.

## Tests

`tests/serialization/remembered_closer` compares the spans with a parser that tries every position,
on many random texts over marks, letters, spaces, line breaks and backslashes, and counts the
characters searched on hostile texts.
