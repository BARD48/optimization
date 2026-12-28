# Fallback before the first item only

`reliability.first_byte_fallback`

## Problem

An answer arrives in pieces and is passed on as it comes. The source breaks in the middle, the
program opens a second source and goes on. The reader gets the beginning of one answer and the
whole of another, with nothing to show where they meet.

## When to use it

- Pieces are given to a reader at once: a proxied download, generated text, rows of an export.
- There is a second source that gives an equally good answer, but not the same bytes.

## Approach

Until the first item, nothing was promised, so any source will do. From the first item on, stay with
that source. If it fails later, end the stream and mark it as incomplete, and let the consumer
decide: show a note, or throw it away and ask again.

## Baseline implementation

[baseline.py](baseline.py) opens the next source after an error, wherever it happened.

## Optimized implementation

[optimized.py](optimized.py) offers `stream_with_fallback` and `stream_with_fallback_async`. Sources
are functions, called only when needed. The first item is fetched before anything is given out. A
source that fails until then with an availability error is closed, and the next one is opened. After
the iteration the stream object tells what happened:

| Attribute | Meaning |
|---|---|
| `complete` | the source came to its regular end |
| `error` | what cut the stream short, or `None` |
| `source` | index of the source that was used |
| `passed_over` | errors of the sources before it |

## Usage

```python
from velopt.reliability import stream_with_fallback


def main_source():
    raise ConnectionRefusedError("down")
    yield


def spare_source():
    yield from ["one", "two", "three"]


with stream_with_fallback([main_source, spare_source]) as stream:
    for piece in stream:
        print(piece)
if not stream.complete:
    print("cut short by", stream.error)
print("source", stream.source, "after", stream.passed_over)
```

With async sources: `async with stream_with_fallback_async([...]) as stream: async for ...`. Run the
example with `velopt demo reliability.first_byte_fallback`.

## Benchmark

```bash
velopt bench reliability.first_byte_fallback --quick
```

Some of the requests lose their main source, at the start or somewhere in the middle. Answers must
be equal wherever the baseline did not mix two sources. Where it did, the result must be the clean
first part, marked incomplete. Reported are mixed answers and marked ones.

## Time complexity

O(n) for n items, plus the time the failed sources needed to fail.

## Space complexity

One item. Nothing is buffered.

## Trade-offs

- A late error costs the reader the rest of the answer, although a second source exists. If the
  reader can wait, buffer the answer and use the first complete one instead.
- If both sources give the same bytes, resume the second one at the right position instead.
- Two function calls more for each item than reading the source directly.

## Limitations

- **Look at `complete`** after the iteration, or call `raise_if_incomplete()`. A late error is not
  raised by itself.
- Only errors listed in `unavailable` lead to the next source, by default `ConnectionError` and
  `TimeoutError`. Libraries often have their own classes: pass them. Other errors before the first
  item reach the caller.
- An empty answer that ends properly is an answer. It is complete and causes no fallback.
- There is no time limit here. A source that hangs has to raise `TimeoutError` itself.
- A source is closed with its `close` or `aclose` when it has one, also after `break` inside the
  `with` block and on cancellation. An error while closing is ignored.
- One consumer for each stream object. Different streams are independent of each other.

## Tests

`tests/reliability/first_byte_fallback` runs the same cases sync and async: a failure at each
position, foreign errors, empty answers, order and number of openings, closing in every way a stream
can end, and cancellation while waiting for the first and for a later item.
