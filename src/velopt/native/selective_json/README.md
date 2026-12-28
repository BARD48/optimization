# One JSON member through a native scan

`native.selective_json`

## Problem

An answer of several megabytes arrives, and the program needs one small member of it. `json.loads`
builds every number, list and string of the document first, only to throw them away.

## When to use it

- Documents are large, and one top-level member is wanted from each.
- Damage anywhere in the document must still be noticed.
- Several threads read such documents: the native scan lets go of the interpreter lock.

## Approach

Checking a document does not need any objects. A compiled scanner steps over it once, remembers
where the wanted value starts and ends, and Python decodes only that piece. The scanner may say "I do
not judge this one", and then the ordinary parser reads the same bytes from the start.

## Baseline implementation

[baseline.py](baseline.py) is `json.loads(data)[name]` with clear errors for a document that is not
an object and for a missing member.

## Optimized implementation

[optimized.py](optimized.py):

1. Turns the input into `bytes`, which cannot change while the scanner reads them.
2. Calls the scanner. It checks the encoding and the grammar of the whole document in one loop,
   without calling itself, compares top-level names with their escapes resolved, and keeps the
   place of the last match.
3. Decodes the found piece with `json.loads`.
4. If the scanner declines, or is not installed, lets `json.loads` read the original input. That is
   also how every error is made, so messages and positions are the usual ones.

## Usage

```python
from velopt.native import FieldError, extract_field, native_available

answer = b'{"items": [[0.25, 0.5], [1.5, 2.0]], "usage": {"units": 14}}'
assert extract_field(answer, "usage") == {"units": 14}
assert extract_field(answer, "error", default=None) is None
print("native scan" if native_available() else "json.loads")

try:
    extract_field(answer, "error")
except FieldError as error:
    print(error)
```

| Argument | Meaning |
|---|---|
| `data` | `bytes` or `bytearray` in UTF-8, or `str` |
| `name` | the member's name, after escapes are resolved |
| `default` | returned when the member is missing; without it, `FieldError` is raised |

Run the example with `velopt demo native.selective_json`.

## Benchmark

```bash
velopt bench native.selective_json --quick
```

Compares `json.loads`, the pure Python way of `velopt.serialization`, and the native scan. Without
the extension the last one is skipped. Three data sets are mostly numbers; `text` is mostly short
strings.

## Time complexity

O(n) in the length of the document for all variants. The scan looks at each byte about twice and
converts no number.

## Space complexity

The scan needs a fixed, small amount of memory. A `str` or `bytearray` is copied to `bytes` first.
The baseline holds all objects of the document at once.

## Trade-offs

- **Without the extension there is nothing to gain here**: the function is then `json.loads`. Use
  `velopt.serialization.extract_field`, which saves work in pure Python as well.
- A document the scanner declines is read twice, once up to the point of doubt and once by
  `json.loads`. If most of your documents are damaged or very deeply nested, the scan is wasted.
- For documents of a few hundred bytes, the calls weigh as much as the parsing they save.
- If you need several members, decode the document once.

## Limitations

- Top-level members only, and strict UTF-8 only, as in `velopt.serialization.extract_field`.
- Declined, and so read by `json.loads`: a byte order mark, NUL bytes and other encodings, bad
  UTF-8, control characters in strings, names with half a surrogate pair, more than 200 levels of
  nesting, integers of more than 640 digits, and every kind of damage.
- A panic in the scanner counts as declined. A crash of native code (an abort, a stack overflow, a
  memory fault) ends the process, and Python cannot catch it.
- Thread-safe. The native part cannot be interrupted while it runs. On an event loop, give very
  large documents to a thread.

## Tests

`tests/native/selective_json` runs every test with the extension and without it. It compares value,
exception type and message with `json.loads` on generated documents, on every prefix of a document,
on every deletion of one byte and on every change of one byte, and tries deep nesting, long
integers, surrogates and other encodings.
