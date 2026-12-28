# Fixed decimals for many numbers

`native.fixed_decimals`

## Problem

Writing a column of floats as `0.123457,-0.500000,...` formats each number by itself. Every number
becomes a float object, a format call and a small string before the pieces are joined.

## When to use it

- Thousands of numbers go into one text: a CSV column, a vector literal, a data file.
- The text must be the same as Python's, because it is compared, hashed or used as a key.
- The numbers are in an `array("d")`, or can be.

## Approach

Write all digits into one text in one go. The difficult part is not speed but rounding: a float is a
binary fraction, and the digits must be those of its exact value. An integer calculation gives them
without a doubt.

## Baseline implementation

[baseline.py](baseline.py) formats with an f-string in a loop and joins the pieces.

## Optimized implementation

[optimized.py](optimized.py):

- With the extension, one call writes the whole text. A float is an integer times a power of two.
  Multiplied by the power of ten that belongs to the decimals, it becomes a division of integers.
  Its remainder says exactly whether to round down, up, or, at a true half, to the even digit.
- Without it, one `%` template for all numbers does the work in a single format call.
- NaN and infinity are refused, because a reader of fixed decimals does not expect letters.

## Usage

```python
from array import array

from velopt.native import format_fixed

assert format_fixed(array("d", [1, 0.5, -2.25])) == "1.000000,0.500000,-2.250000"
assert format_fixed([0.125, 0.375], decimals=2, separator=" ") == "0.12 0.38"
```

| Argument | Meaning |
|---|---|
| `values` | an `array("d")`, or any iterable of numbers, which is packed into one |
| `decimals` | digits after the point, 0 to 17; default 6 |
| `separator` | text between two numbers; default a comma |

Run the example with `velopt demo native.fixed_decimals`.

## Benchmark

```bash
velopt bench native.fixed_decimals --quick
```

Compares formatting one by one, one template for all, and the native call. The texts must be equal.
The native variant needs the extension.

## Time complexity

O(n) in the number of characters for all variants.

## Space complexity

The text, and for a moment a second copy of it when it becomes a Python string. The native call also
copies the numbers, 8 bytes each. The baseline holds a string object for each number until they are
joined.

## Trade-offs

- For a few numbers, an f-string is clearer and just as quick.
- Numbers in a list are packed into an array first, which costs a part of the gain.
- Fixed decimals lose information: small values become zero, and large ones get long. If the text
  must read back as the same float, use the shortest exact form, `repr`.

## Limitations

- `ValueError` for NaN, infinity or wrong `decimals`; `TypeError` for values that are not numbers.
- `Decimal` and `Fraction` values are converted to floats first, so their extra digits are lost.
- Do not change the array from another thread during the call. The numbers are copied while the
  interpreter lock is held, so a change is either in the text or not, but numbers are never mixed.
- Thread-safe otherwise. The native call cannot be interrupted.

## Tests

`tests/native/fixed_decimals` runs with the extension and without it. It compares the text with
Python's `format` for random bit patterns, exact halves for every number of decimals, the largest
and smallest floats, integers around 2^53 and 2^64 and signed zeros, and covers separators, empty
input and refused values.
