# Wide steps for long runs of digits

`native.digit_runs`

## Problem

Text that is mostly numbers is checked before it is stored or sent on. In Python every entry becomes
an object and a match. Compiled code needs no objects, but its loop asks for each single byte
whether it is a digit, and in a list of floats nearly all bytes are digits. Testing eight bytes at
once looks like the cure, but it makes lists of short numbers slower.

## When to use it

- Long lists of numbers, such as exported measurements, vectors or identifiers.
- The text is to be checked or skipped, not converted.
- Damage must be found, with its place.

## Approach

A run of digits needs no decision for each byte, only its end. A processor can test eight bytes in
one integer: take them as one word, turn the digits into the values from 0 to 9 with an exclusive
or, and add a constant that sets the top bit of every byte from ten on. If no such bit is set, all
eight bytes were digits, and the loop goes on eight bytes further. If one is set, the lowest one is
the end of the run.

That is little work for eight bytes, but the place where the run ends is now the result of a
calculation, and nothing behind it can start before it is known. A loop over single bytes ends with
a branch. The processor guesses it, usually rightly if the runs are short or alike, and is already
busy with the next number. So the first digits are taken one by one, and words are used only for
what is longer.

## Baseline implementation

[baseline.py](baseline.py) splits the text and holds each entry against a regular expression.

## Optimized implementation

[optimized.py](optimized.py) checks the arguments and calls the extension. There, `digit_run` in
`native/crates/velopt-core/src/numbers.rs`:

1. Looks at the first twelve digits one by one. Whole numbers, dates, seconds since 1970 and six
   decimals end there.
2. Takes eight bytes as a little-endian word, so that the first byte is the lowest one.
3. Marks the bytes that are no digits. The addition works on the lower seven bits of each byte and
   its largest sum fits into eight bits, so no byte disturbs its neighbour and every mark is exact.
4. Counts the zero bits below the first mark. Without a mark it goes on with the next word.
5. Looks at the last seven or fewer bytes one by one. It never reads past the end.

Around it stands the grammar of a number: sign, digits, point, digits, exponent. If the list is
wrong, the extension only says so, and Python looks for the place and makes the error. For that, and
without the extension, one regular expression runs over the whole list. It never gives an entry back
(a possessive repeat, `*+`), so it makes no object for an entry and stops where the first wrong one
starts. The JSON scanner of `native.selective_json` and
`native.fused_vectors` steps over digits with the same function.

## Usage

```python
from velopt.native import NumberListError, count_numbers

assert count_numbers(b"0.25,-3,1e-7") == 3
assert count_numbers(b"1\t22\t333", b"\t") == 3
try:
    count_numbers(b"0.25,,3")
except NumberListError as error:
    assert error.position == 5
```

| Argument | Meaning |
|---|---|
| `data` | the list as `bytes` |
| `separator` | the one byte between two numbers; not a digit and none of `+-.eE` |

Run the example with `velopt demo native.digit_runs`.

## Benchmark

```bash
velopt bench native.digit_runs --quick
```

Compares the split list with one regular expression over the whole list, which is what you get without
the extension, and with the extension in three ways: byte by byte, only in words, and first bytes,
then words. So the effect of the wide step can be told from the effect of compiled code. The first
three data sets are floats printed in full; `identifiers` have 32 digits, `six_decimals` are written
with six decimals, and in `short_numbers` no run is longer than two digits.

## Time complexity

O(n) for all variants. Behind the twelfth digit one round does for eight digits instead of one.

## Space complexity

O(1), with the extension and without it. The baseline makes a list with one object for each entry.

## Trade-offs

- Compiled code is by far the larger part of the gain. The wide step adds to it for long runs only.
- Words from the start are the wrong choice for ordinary numbers; compare the two ways in the
  results for `short_numbers` and `six_decimals`. For runs that are all longer than about 20 digits
  they are the better one, by a little.
- Twelve is a compromise. A run that ends just behind it pays for both ways.
- Instructions that handle 16 or more bytes are faster still on very long runs, but they need code
  for each kind of processor and a way to choose at run time.

## Limitations

- Numbers are written as in JSON: no `+` in front, no leading zeros, no `NaN`, no spaces.
- Only the form is checked. A number may be too large for a float.
- ASCII digits only. Digits of other alphabets are refused.
- `NumberListError` (a `ValueError`) names the first wrong entry; finding it takes a second look at
  the text.
- Thread-safe. The extension releases the interpreter lock and cannot be interrupted.

## Tests

`tests/native/digit_runs` runs with the extension and without it. It puts every possible byte at every
place of a long number, damages random lists at random places and compares the verdict and the
position with Python's JSON parser, and tries the three ways of the extension on the same lists. The
tests in Rust try every byte value at every place of three words, pairs of other bytes in one word,
and all lengths and offsets of a run, for all three ways.
