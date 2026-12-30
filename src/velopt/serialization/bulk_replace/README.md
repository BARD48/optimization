# Replacing a few letters in text

`serialization.bulk_replace`

## Problem

Text is prepared for a search or a comparison by replacing a handful of letters: `ç` with `c`, `ß` with
`ss`. `str.translate` is the usual tool. For text with characters outside ASCII, it looks every character
up in a dictionary, including all those it does not change.

## When to use it

- The mapping has a few letters, up to a few dozen.
- The text is not plain ASCII, or many texts are processed.

## Approach

`str.replace` searches for one character in C and copies the stretches between the hits. A few searches
over the text are cheaper than a dictionary lookup for each character. The replacements must run in an
order in which none of them changes the output of another.

## Baseline implementation

[baseline.py](baseline.py) builds a table with `str.maketrans` and calls `str.translate`.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks the mapping: single characters to strings.
2. Orders the letters. In `{"a": "b", "b": "c"}`, `b` goes first; otherwise the new `b`s would become
   `c`s too.
3. If letters wait for each other in a circle, as in a swap, or if there are many letters, it uses
   `str.translate`. The result is the same in every case.

## Usage

```python
from velopt.serialization import fold_letters, letter_folder

fold = letter_folder({"ç": "c", "ş": "s", "ß": "ss"})
assert [fold(name) for name in ("maça", "Straße")] == ["maca", "Strasse"]

# A single text, and a swap, for which no order of replacements would be right.
assert fold_letters("left/right", {"/": "\\", "\\": "/"}) == "left\\right"
```

Run the example with `velopt demo serialization.bulk_replace`.

## Benchmark

```bash
velopt bench serialization.bulk_replace --quick
```

The table is compared with the function of this module and with `replace` for every letter. The data set
`words` holds single words, where the calls themselves weigh most, and `many letters` shows why the
module goes back to the table there.

## Time complexity

O(n × k) for n characters and k letters, with a very small constant, against O(n) with a large one.
Ordering the letters is O(k²) at most, once.

## Space complexity

One copy of the text at a time. A letter that does not occur makes no copy.

## Trade-offs

- The more letters, the less there is to gain. From a certain number on, the table wins, and the module
  uses it.
- If every text is plain ASCII and the letters are not, see `serialization.ascii_shortcut`: nothing has to
  be done at all.
- For single short words both ways cost about the same.
- `fold_letters` checks and orders the mapping on every call. For many texts, keep the function that
  `letter_folder` returns.

## Limitations

- Keys are single characters. Longer sequences need `str.replace` calls that you order yourself, or a
  regular expression.
- Text is not normalised: `é` as one code point and as `e` with a combining accent are different.
- `ValueError` is raised for a key that is not one character or a value that is not a string.
- The returned function holds no changing state. Threads can share it, and it does not wait.

## Tests

`tests/serialization/bulk_replace` compares the result with `str.translate` for every code point, for random
texts and mappings with chains, circles, growth and deletion, and checks the order and the errors.
