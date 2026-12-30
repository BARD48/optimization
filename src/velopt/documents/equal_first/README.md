# Equality before similarity

`documents.equal_first`

## Problem

To see whether a document changed, or whether two readings of a page agree, each pair of texts is
given to a sequence matcher. Its work can grow with the square of the length, and it does all of it
even when the two texts are the same, which is the most frequent case.

## When to use it

- Pairs of texts are scored for similarity and many of them are equal.
- The score itself is needed; if only "changed or not" is asked, compare for equality and stop.

## Approach

Ask the cheap question first: are they equal, or is one of them empty? Only the rest needs the
matcher.

## Baseline implementation

[baseline.py](baseline.py) runs `difflib.SequenceMatcher` on every pair.

## Optimized implementation

[optimized.py](optimized.py) returns 1.0 for equal texts and 0.0 if exactly one is empty, and runs
the same matcher for all others. The number is the same for every pair.

## Usage

```python
from velopt.documents import text_similarity

print(text_similarity("The same page.", "The same page."))  # 1.0
print(text_similarity("The same page.", "The sane page!"))
print(text_similarity("The same page.", ""))  # 0.0
```

## Benchmark

```bash
velopt bench documents.equal_first --quick
```

Ten pairs of page texts, eight of them equal. The numbers must be identical. The gain follows the
share of equal pairs: with none, there is nothing to gain.

## Time complexity

Equal texts: O(n), one comparison of memory. Different texts: that of the matcher, up to O(n²) for
ordinary text and worse in the extreme.

## Space complexity

O(1) for equal texts. The matcher keeps an index of all positions of the second text.

## Trade-offs

- For pairs that differ, one comparison is added. It stops at the first difference.
- If nearly every pair differs, look for a cheaper measure instead, for example a comparison word by
  word or line by line.

## Limitations

- `autojunk=False` is set in both variants. The matcher's default skips frequent signs in texts of
  200 signs or more. It is faster and gives other numbers; it can even score two long texts as 0
  that differ by a single sign at the beginning.
- Case, spaces and Unicode forms count. Normalise both texts first if they should not.
- The matcher is not symmetric: `(a, b)` and `(b, a)` can differ slightly.
- Long texts that differ remain slow. No time limit is applied.
- No state: safe to call from any number of threads.

## Tests

`tests/documents/equal_first` compares the numbers with the matcher's on hundreds of random pairs
and on hard ones, checks that equal and empty texts never reach the matcher and that different ones
always do, and shows why the matcher's default setting is not used.
