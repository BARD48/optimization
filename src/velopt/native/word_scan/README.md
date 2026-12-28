# Many known words in one pass

`native.word_scan`

## Problem

A program marks known terms in long texts. The regular expression finds each word, and for every one
of them, known or not, Python makes a match object and a string and looks it up in a dictionary.
Most of these objects belong to words nobody asked for.

## When to use it

- The list of words is fixed and used for many texts, or for long ones.
- Whole words count, and a word is what `\w+` matches.
- The texts are mostly ASCII. Others work too, without the advantage.

## Approach

Do the search for word borders, the hashing and the lookup in one compiled loop, and create Python
objects only for finds. That works on bytes, and in ASCII text a byte is a character. For all other
texts, use the regular expression, which knows the letters of every alphabet.

## Baseline implementation

[baseline.py](baseline.py) uses `\b\w+\b` with `finditer` and a dictionary.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks the list once: each entry must be one word, and no two entries may be the same.
2. Builds a hash table in the extension. Words with letters outside ASCII stay out of it, because no
   ASCII text can hold them.
3. For ASCII text, a table of 256 entries says for each byte whether it belongs to a word and, with
   `ignore_case`, which letter it counts as. The loop computes the hash while it looks for the end
   of the word.
4. For other text, or without the extension, falls back to a regular expression and a dictionary.

## Usage

```python
from velopt.native import WordScanner

scanner = WordScanner(["cache", "index"], ignore_case=True)
text = "Index the cache; cached is another word."
assert scanner.find(text) == [(0, 5, 1), (10, 15, 0)]
assert [text[start:end] for start, end, _ in scanner.find(text)] == ["Index", "cache"]
```

| Argument | Meaning |
|---|---|
| `words` | the known words; each must match `\w+` as a whole |
| `ignore_case` | `A` to `Z` count as `a` to `z` |

`find` returns `(start, end, number)`: positions in the `str`, and the word's place in the list. Run
the example with `velopt demo native.word_scan`.

## Benchmark

```bash
velopt bench native.word_scan --quick
```

Compares the regular expression with the scanner. Without `--quick` there are also texts in which
every word is known, so that each one becomes a tuple in both variants, and a text with letters
outside ASCII. The scanner variant needs the extension.

## Time complexity

O(n) in the length of the text, whatever the number of known words. Building the scanner is O(size
of the list).

## Space complexity

The hash table and one tuple for each find. A text is not copied.

## Trade-offs

- Where nearly every word is known, most of the time goes into the tuples of the result, and the
  gain is smaller.
- Without the extension, or with one letter outside ASCII in the text, this is the regular
  expression again. Splitting a mixed text into lines lets the ASCII lines take the quick way.
- For one or two words, `str.find` or a small regular expression is simpler and quick.

## Limitations

- Whole words only: no parts of words, no phrases of several words.
- `ignore_case` folds ASCII letters only. For full Unicode case folding, apply `casefold()` to words
  and text beforehand; positions can then differ from the original text.
- `ValueError` for an entry that is empty, holds a space or a hyphen, or repeats another one.
- Thread-safe: a scanner never changes. The native search releases the interpreter lock and cannot
  be interrupted.

## Tests

`tests/native/word_scan` runs with the extension and without it. It compares the finds with the
regular expression on random texts, with and without other alphabets, for every ASCII character
next to a word, for many words and for both ways of comparing case, and covers refused lists.
