# The same similarity through substring search

`documents.substring_similarity`

## Problem

`difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()` goes through all positions where the
two texts have the same character, in Python. For long texts that are mostly equal, such as two
readings of one page, it becomes very slow.

## When to use it

- The matcher's number or its matching blocks are needed, exactly.
- The texts are long and alike.
- If most pairs are equal, `documents.equal_first` is enough for those; the two can be joined.

## Approach

The ratio is defined by the longest common contiguous block, then the same to its left and to its
right. Only the way of finding that block is free. The runtime's substring search and prefix test
compare whole pieces in compiled code, so ask them: is there a block longer than the best one so
far that begins here?

## Baseline implementation

[baseline.py](baseline.py) runs the standard library's matcher.

## Optimized implementation

[optimized.py](optimized.py), for each region, taken from an explicit stack:

1. At a position of the first text, search the second for the piece that is one longer than the best
   block so far. Extend a hit as far as it goes, in growing and then shrinking steps.
2. Once the best block is long, several positions are ruled out at a time: every longer block that
   begins in the next half block length holds one common piece, so only that piece is searched.
3. Among equally long blocks, take the one that begins earliest in the first text, then in the
   second. This is the matcher's choice. It matters: with another choice the remainders differ, and
   so can the total.

Common beginnings and ends are **not** cut off first. The longest block may run elsewhere, and then
the number changes: for `"aaa"` and `"abaa"`, and for `"bbb"` and `"babb"`.

## Usage

```python
from velopt.documents import matching_blocks, similarity

print(similarity("The same page.", "The sane page!"))
print(matching_blocks("The same page.", "The sane page!"))
```

## Benchmark

```bash
velopt bench documents.substring_similarity --quick
```

Long texts, each against a copy with many, some or one changed sign; the numbers must be identical.
The data set `unrelated` holds two texts without a common character, where the matcher is faster.

## Time complexity

About O(n × n / L) character comparisons in compiled code for a longest block of length L, per level
of remainders. The worst case stays quadratic or worse: short blocks everywhere, or periodic texts
where one piece occurs at very many places.

## Space complexity

O(number of blocks), and temporary slices up to the block length. The matcher keeps an index of
all positions of the second text.

## Trade-offs

- **It does not always pay.** For texts with nothing in common the matcher only looks up each
  character, while this code searches the other text for it: quadratic, though with a very small
  constant. For short texts both are fast and there is little to win.
- Periodic or very uniform long texts stay slow here too.
- If an approximate measure is enough, a comparison by words or lines is cheaper than both;
  `indexing.bound_cascade` shows how to rule out most candidates before any exact measure.

## Limitations

- Only `str`, and only the setting `isjunk=None, autojunk=False`. The matcher's default skips
  frequent characters in long texts and gives other numbers.
- No `get_opcodes`, no `quick_ratio`; the opcodes can be derived from the blocks.
- The ratio is not symmetric, as in the matcher.
- No time limit and no state: safe to call from any number of threads.

## Tests

`tests/documents/substring_similarity` compares blocks and ratio with the matcher's on thousands of
random pairs over tiny alphabets (many ties), with both search modes, on long repetitive and Unicode
texts; shows that another tie rule or cutting common ends gives other totals; and counts the
searches for long, equal texts.
