# Join split words with a second reading as the witness

`documents.joined_fragments`

## Problem

The text layer of a document can hold words torn into pieces by letter spacing: "in for ma tion". A
search for the word finds nothing. A second reading, recognised from the picture of the page, knows
the word, but makes mistakes of its own in the characters. Replacing the exact text with it trades
one damage for another, and reading every page with an expensive reader costs more and is no
guarantee either.

## When to use it

- The exact characters matter: names, numbers, codes.
- A second reading of the same page exists or is cheap enough for the pages that need it.
- The layer's fault is spaces inside words.

## Approach

Collect the vocabulary of the second reading. In the layer, find runs of short pieces and join
neighbours only if the joined form is a word of that vocabulary. Among all ways of reading a run,
take the one that explains the most characters as known words, and of equal ones the one that
removes the fewest spaces. All characters come from the layer.

## Baseline implementation

[baseline.py](baseline.py) closes up runs of single letters and needs no second reading.

## Optimized implementation

[optimized.py](optimized.py):

1. `reading_vocabulary(reading)` gives the words of the second reading, without punctuation and
   case. A word divided at a line end counts as one.
2. `join_fragments(layer, words)` removes spaces between pieces. Pieces that stand apart and are
   words themselves count as explained too, so two real words are never joined: "in to" stays,
   although "into" is a word.
3. The choice is made for the whole run by dynamic programming. Taking the longest join from the
   left would be wrong: in "pass wo rd sm ith", with "pass", "password" and "wordsmith" known,
   it takes "password" and leaves "sm ith" torn.
4. Across a line that ends with a hyphen, pieces may form one word. Hyphen and break stay.
5. `check_coverage(text, words)` says how much of the second reading the layer holds. If it misses
   much, use something else for this page.

## Usage

```python
from velopt.documents import check_coverage, join_fragments, reading_vocabulary

words = reading_vocabulary("Public information, sect1on 12.")
repaired = join_fragments("Public in for ma tion, sec tion 12.", words)
print(repaired.text)  # "sec tion" stays: the second reading misread the word
print(repaired.joins)
print(check_coverage(repaired.text, words))
```

Run the example with `velopt demo documents.joined_fragments`.

## Benchmark

```bash
velopt bench documents.joined_fragments --quick
```

Pages of made-up words, of which a share is torn, and a second reading with misread letters.
`torn_places_left` counts wrong spaces that remain, `word_borders_lost` real borders that were
closed. In `undamaged` there is nothing to repair: the work is wasted, and any border lost is pure
harm.

## Time complexity

O(length of the text) for a bounded length of pieces and runs: each piece begins at most
`longest_run - 1` candidates. The vocabulary and the coverage are linear too.

## Space complexity

O(length of the text + words).

## Trade-offs

- A word that the second reading misread, or did not see, stays torn.
- Raising `short` reaches words torn into longer pieces and gives more chances to join wrongly.
- The vocabulary of one page is small. That is what keeps wrong joins rare; a dictionary of the
  whole language would join far more that should stay apart.
- `documents.render_on_need` decides which pages need the second reading at all, and
  `documents.bulk_text` reads the layer.

## Limitations

- **A wrong join is possible**: two neighbours, not both known words, whose joined form is a word
  elsewhere on the page. For instance "for ma" becomes "forma" if the second reading misread "ma".
  "Never joins two words" holds only for words that are in the vocabulary.
- Where the page really says "in to" and the second reading saw only "into", but not "in" or "to",
  they are joined.
- A torn word whose every piece is itself a known word stays torn.
- Pieces longer than `short`, pieces with digits, and pieces with punctuation between them are not
  joined. Words torn across a tab or a line break without hyphen are not joined.
- The reverse damage, two words run together, is not repaired.
- A divided compound whose hyphen is real ("self-" / "made") is looked up without the hyphen.
- Scripts written without spaces between words are outside what this can do.
- Pure functions, safe from any thread.

## Tests

`tests/documents/joined_fragments` compares the choice with a search through all ways on thousands
of random lines, checks that only spaces disappear, that known words are never joined, the case in
which a greedy choice fails, hyphens at line ends, case folding, coverage, the number of look-ups,
and texts damaged by a seeded function.
