# Reuse the holders of a call made for every item

`native.reused_outputs`

## Problem

A native library gives some details only item by item, for example several numbers about one
character through output pointers. A comfortable wrapper creates new holders and new references
for each item and looks its functions up each time. Over a long sequence that overhead can cost
more than the work inside the library.

## When to use it

- A function writes through pointers and there is no call for a whole range.
- It is called for thousands of items in one go.
- A profile shows the time in the wrapper and not in the library.

## Approach

Call the low level function directly. Make the holders and their references once, overwrite them
for each item and copy the values out before the next call. Keep what must stay: the check of
every status, and the comfortable route for rare items that need more care.

## Baseline implementation

[baseline.py](baseline.py) makes new holders and references for every item.

## Optimized implementation

[optimized.py](optimized.py):

1. One holder and one reference for each output, made once for each call of `read_each`.
2. Before each call the holders are set back to zero or `None`. A function that leaves an output
   alone would otherwise show the value of the item before.
3. The status is checked before anything is read. A failure raises `CallFailed` with the position
   of the item.
4. The values are copied into a tuple at once. The holders never leave the function.
5. Items for which `special` is true go to `plain`, the comfortable route.

## Usage

```python
import ctypes
import ctypes.util
import sys

from velopt.native import read_each

library = ctypes.CDLL("msvcrt" if sys.platform == "win32" else ctypes.util.find_library("m"))
frexp = library.frexp
frexp.argtypes = [ctypes.c_double, ctypes.POINTER(ctypes.c_int)]
frexp.restype = ctypes.c_double

print(read_each(frexp, [1.0, -6.5], [ctypes.c_int], succeeded=None))  # [(0.5, 1), (-0.8125, 3)]
```

The boxes of all characters of a PDF text page (extra `documents`), in the order in which the
library writes them, left, right, bottom, top:

```python
def character_boxes(textpage):
    import pypdfium2.raw as raw

    characters = range(textpage.count_chars())
    return read_each(
        raw.FPDFText_GetCharBox, characters, [ctypes.c_double] * 4, fixed=(textpage,)
    )
```

## Benchmark

```bash
velopt bench native.reused_outputs --quick
```

Numbers split by `frexp`, and the character boxes of a page. The rows must be equal. With a
handful of items there is nothing to gain.

## Time complexity

O(items × outputs), as with the baseline. Only the constant of each step is smaller.

## Space complexity

O(outputs) of holders, and the rows that are returned.

## Trade-offs

- You call the low level function and take over what the wrapper did: argument order, status,
  units and special cases. Test the rows against the wrapper.
- The call itself still crosses into the library once per item. If the library has a call for a
  range, use that (`documents.bulk_text` does so for the text of a page). For your own compiled
  code, hand over a whole batch (`native.coarse_call`).
- Setting up costs about as much as some items. A handful of items does not pay.
- The gain is smaller when the library does much work per item.

## Limitations

- Outputs are simple types with one value. Structures and arrays are refused. A `c_char_p` value
  is copied when it is read, but who frees the memory behind it stays your business.
- An output that is also an input starts at zero, like a new holder. Other start values cannot be
  given.
- A failure ends the whole call; rows read before are dropped.
- `errcheck` and `errno` settings of the bound function apply as they are.
- One varying argument per item. Further arguments are the same for all items (`fixed`).
- The library's rules on threads stay: PDFium, for one, allows one thread at a time.

## Tests

`tests/native/reused_outputs` compares the rows with the baseline for C functions and for a
function written in Python that fails or writes nothing where told; counts the holders; checks
that a failure in the middle stops at the same item, that values are copied before the next call,
that special items take the other route, that threads do not share holders, and, with `pypdfium2`,
that character boxes equal those of the library's wrapper.
