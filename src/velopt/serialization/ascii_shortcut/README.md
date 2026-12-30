# A short cut for plain ASCII text

`serialization.ascii_shortcut`

## Problem

Names, words and identifiers are normalised, case-folded and freed from accents before they are compared.
These steps look every character up in the Unicode tables. In most collections the large majority of the
texts is plain ASCII, where all of it comes down to turning capitals into small letters.

## When to use it

- Many short texts are made comparable, and most of them are ASCII.
- The result must still be right for every other text.

## Approach

CPython stores for every string whether it is ASCII, so `str.isascii()` answers at once. If it is, call
`str.lower()`. If not, do all the steps.

This is only right because each step was looked at: ASCII characters are their own normal form,
`casefold` equals `lower` for them, and none of them is an accent.

## Baseline implementation

[baseline.py](baseline.py) runs all steps for every text.

## Optimized implementation

[optimized.py](optimized.py) has two functions that begin with the same question:

1. `casefold_text`: normalisation (NFKC), case folding, and normalisation again.
2. `search_text`: the same, and accents are left out. The accents are found through a table for
   `str.translate` that fills itself, so each character is looked up in the Unicode data once.

## Usage

```python
from velopt.serialization import casefold_text, search_text

assert casefold_text("HELLO") == "hello"
assert casefold_text("Straße") == casefold_text("STRASSE")
assert casefold_text("e\u0301") == casefold_text("É") == "é"
assert search_text("Crème Brûlée") == "creme brulee"
```

Run the example with `velopt demo serialization.ascii_shortcut`.

## Benchmark

```bash
velopt bench serialization.ascii_shortcut --quick
```

Nine names in ten are ASCII. In the data set `no ascii` the short cut never applies, which shows what the
question costs.

## Time complexity

O(n) for both. For ASCII text, one pass in C replaces three or more.

## Space complexity

One new string. The table of accents holds at most one entry for each code point that was met.

## Trade-offs

- If hardly any text is ASCII, there is nothing to gain. The question itself costs very little.
- If you need only `text.lower()`, call it. CPython already has its own short cut there.
- The same idea fits other steps, such as transliteration tables, only after you have proved that they do
  nothing else to ASCII text.

## Limitations

- The results are keys for comparison, not text to show.
- `search_text` loses distinctions that matter in some languages. Letters such as `ø`, `ł` and `ı` are
  letters of their own and stay; `serialization.bulk_replace` can fold them.
- Case folding is not language-specific: a Turkish capital `I` becomes `i`.
- Keys of non-ASCII text can change with the Unicode version of a new Python. Stored keys must then be
  rebuilt.
- Both functions accept any `str`, raise nothing, and are safe in threads. They do not wait.

## Tests

`tests/serialization/ascii_shortcut` compares both functions with the full steps for the code points of
all planes that hold letters, for all pairs of ASCII characters and for random texts, and checks that ASCII text skips the Unicode tables.
