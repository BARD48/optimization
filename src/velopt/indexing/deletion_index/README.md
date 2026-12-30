# Deletion index for one edit

`indexing.deletion_index`

## Problem

A misspelt word should find its neighbours in a vocabulary. Comparing it with every word, even with
a quick check for one edit, takes time in proportion to the vocabulary, for every single lookup.

## When to use it

- Many lookups go to the same vocabulary.
- One wrong, missing or extra letter is all that must be forgiven.
- There is memory to spare: the index is several times as large as the words.

## Approach

Trying all ways to change the asked word means trying the whole alphabet in every place. Deleting
needs no alphabet. If two words are one edit apart, they become equal when at most one letter is
deleted from each: from the longer one for an extra letter, from both for a replaced one. File every
word under all these forms, look up the same forms of the asked word, and check the few candidates
exactly.

## Baseline implementation

[baseline.py](baseline.py) goes through the vocabulary, skips words of another length, and checks
the rest from left to right.

## Optimized implementation

[optimized.py](optimized.py):

1. Files each word under itself and under every form with one letter deleted. In a run of equal
   letters the form is the same whichever is deleted, so it is filed once.
2. `find` collects the words filed under the forms of the asked word.
3. It checks each with `within_one_edit`, because two forms can be equal although the words are two
   edits apart ("ab" and "ba" share the form "a").
4. Words longer than `longest_indexed` are not filed. They are compared one by one, and only when
   the asked word is long enough to match one.

## Usage

```python
from velopt.indexing import FuzzyVocabulary

vocabulary = FuzzyVocabulary(["house", "horse", "mouse", "use"])
assert vocabulary.find("hose") == ["house", "horse"]
assert vocabulary.find("mouse") == ["house", "mouse"]
assert vocabulary.find("cat") == []
```

## Benchmark

```bash
velopt bench indexing.deletion_index --quick
```

Twenty misspelt words are looked up by a scan, by an index built for them alone, and by an index
that already exists.

## Time complexity

Building: O(w × n) forms for w words of n letters, each O(n) to make. A lookup makes O(n) forms and
checks the candidates; it does not depend on the size of the vocabulary, except for popular forms.
A scan is O(w).

## Space complexity

Up to n + 1 entries per word, each with a form of about n letters: O(w × n²) characters. This is why
long words are left out of the index. `index_entries` tells the number of entries.

## Trade-offs

- For a handful of lookups, scanning is cheaper than building the index.
- The memory is many times that of the word list. For very large vocabularies, a sorted list with a
  prefix filter or an automaton needs less.
- Vocabularies with many words above `longest_indexed` are scanned in part.
- For two edits the number of forms grows with the square of the word length; this index does not
  offer it.

## Limitations

- Distance 1 only, counted in inserted, missing and replaced characters. Two exchanged letters are
  two edits.
- Characters are code points. Fold case and normalise accents (NFC) before, on both sides.
- The vocabulary is fixed; build a new object to change it. Repeated words are kept once.
- `ValueError` is raised for a negative `longest_indexed`. With 0, everything is scanned.
- Lookups change nothing; threads may share the object.

## Tests

`tests/indexing/deletion_index` compares lookups with the textbook edit distance over random words
of a small alphabet, for many limits of the indexed length, and checks the size of the index.
