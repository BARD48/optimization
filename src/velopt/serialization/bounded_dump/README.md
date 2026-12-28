# The first characters of a JSON text

`serialization.bounded_dump`

## Problem

A log line, an error report or a preview shows the first two thousand characters of a value. The usual
code writes the whole value as JSON and cuts the text. For a payload of many megabytes, nearly all of
that work and memory is thrown away.

## When to use it

- Values are logged or shown up to a limit, and some of them are very large.
- The size is not known beforehand, and the text must be the same as that of a cut `json.dumps`.

## Approach

Cut first, then write. Every string, bracket and number stands for a least number of characters, so a
walk over the value knows when enough of it has been seen to fill the limit.

## Baseline implementation

[baseline.py](baseline.py) is `json.dumps(value)[:limit]`, plus a flag that tells whether something was
cut.

## Optimized implementation

[optimized.py](optimized.py):

1. Looks at a bounded number of parts. If the value is small, it goes straight to `json.dumps`.
2. Otherwise it copies the start of the value. Long strings are shortened, and lists and objects end
   where the certain characters reach the limit.
3. The C encoder writes that copy. The text is cut at the limit, and it is longer than the limit exactly
   when the whole text would be.

## Usage

```python
from velopt.serialization import dumps_limited

text, cut = dumps_limited({"rows": list(range(1_000_000))}, 24)
assert text == '{"rows": [0, 1, 2, 3, 4,' and cut
assert dumps_limited({"ok": True}, 24) == ('{"ok": true}', False)
```

| Argument | Meaning |
|---|---|
| `limit` | the most characters to return, 0 or more |
| `ensure_ascii`, `separators`, `sort_keys`, `default` | as in `json.dumps` |

Run the example with `velopt demo serialization.bounded_dump`.

## Benchmark

```bash
velopt bench serialization.bounded_dump --quick
```

Three payloads are written up to 2000 characters: rows, rows inside an object, and one long string. The
data set `fits` has only values below the limit and shows what the look at the size costs.

## Time complexity

O(limit) for lists, objects and strings, whatever the size of the value. The baseline is O(n). With
`sort_keys`, the names of each visited object are sorted in full.

## Space complexity

O(limit), where the baseline holds the whole text.

## Trade-offs

- For values that fit, the look at the size is extra work, a part of what writing them costs. If all
  your values are small, use `json.dumps`.
- If the value is written in full anyway, for example into a file, cut that text.

## Limitations

- A cut text is not valid JSON.
- Faults behind the limit are not reported: an object that JSON cannot hold raises `TypeError` only if it
  stands in the part that is written. The same is true for a container that holds itself.
- What a `default` hook returns is written in full.
- `indent` and `skipkeys` are not offered.
- The limit counts characters, not bytes. With `ensure_ascii=True` both are the same.
- No state is shared between calls. The value must not change during the call.

## Tests

`tests/serialization/bounded_dump` compares text and flag with the baseline for every limit around the size
of random values, with all options, and counts how many parts of a huge or endless value are looked at.
