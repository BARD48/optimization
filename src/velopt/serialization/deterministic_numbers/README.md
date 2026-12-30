# One text for one number

`serialization.deterministic_numbers`

## Problem

One part of a program writes a number with `str`, another with an f-string, a third with `%g`. The
value is the same, but the text is `0.1`, `0.10000000000000001` or `1.0000000000000001e-01`. Hashes,
cache keys, signatures and file comparisons then see differences that do not exist.

## When to use it

- The text of numbers is compared, hashed, signed or used as part of a key.
- Several programs or modules write the same values.
- Files with numbers are kept under version control, and only real changes should show.

## Approach

Decide on one contract and refuse what does not fit it: the shortest digits that read back to the same
float, or a fixed number of decimals. Integers and floats of equal value get the same text.

## Baseline implementation

[baseline.py](baseline.py) writes the values with three common habits in turn. Each of them is
right by itself, and all read back to the same value.

## Optimized implementation

[optimized.py](optimized.py):

1. Turns an `int` into the float of the same value, or refuses it if there is none.
2. Refuses NaN, infinities and `bool`.
3. Writes the float with `float.__repr__`, so a subclass with a `repr` of its own changes nothing, or
   with a fixed number of decimals.
4. Drops the sign of a zero if you ask for it.

## Usage

```python
from velopt.serialization import format_number, format_numbers

assert format_number(1) == format_number(1.0) == "1.0"
assert format_numbers([0.1, 1e16, -0.0]) == ["0.1", "1e+16", "-0.0"]
assert format_number(2.5, decimals=0) == "2"  # half to even
assert format_number(-0.001, decimals=2, keep_negative_zero=False) == "0.00"
```

| Argument | Meaning |
|---|---|
| `decimals` | `None` for the shortest text that reads back, or 0 to 100 digits after the point |
| `keep_negative_zero` | `False` writes `-0.0` like `0.0`; default: the sign is kept |

Run the example with `velopt demo serialization.deterministic_numbers`.

## Benchmark

```bash
velopt bench serialization.deterministic_numbers --quick
```

The point is not the time. The benchmark reports how many different texts the same values got and how
many characters they take. Before that, it checks that all texts read back to the same values.

## Time complexity

O(n) in the number of values. The shortest digits cost about as much as any other exact format.

## Space complexity

One string for each value.

## Trade-offs

- The checks cost more than a bare f-string. In a loop over trusted floats of one source, a single
  format string is enough.
- Fixed decimals are easier to read and to align, but different values can share a text, and very
  small ones become zero.
- For many numbers of one vector, see `vectors.vector_text`.

## Limitations

- NaN and infinities raise `ValueError`: there is no text for them that all readers accept.
- An integer such as 2^53 + 1, which no float equals, raises `ValueError` instead of being rounded.
- `bool`, `str`, `Decimal` and other types raise `TypeError`.
- The shortest text may have an exponent (`1e-05`). JSON allows that; some other formats do not.
- The functions are pure and safe in threads.

## Tests

`tests/serialization/deterministic_numbers` reads random bit patterns back bit by bit, compares fixed
decimals with exact decimal arithmetic, and covers signed zeros, integers around 2^53, subclasses and
everything that is refused.
