# Approximate phrases by word positions

`indexing.positional_windows`

## Problem

You look for sentences in a long text, and a few words may be different. Sliding every sentence
over the text compares every window with every pattern, although almost all windows have no word in
common with it.

## When to use it

- Quotations, headings or boilerplate must be found again although single words were changed.
- Only a small part of a pattern's words may differ.
- Differences are replaced words. If words can be inserted or missing, use an alignment instead.

## Approach

Suppose d words may differ. Take any d + 1 places of the pattern: a window that is similar enough
must have the same word at one of them at least, otherwise it would already have d + 1 differences.
So the occurrences of d + 1 words name all windows that can qualify. Choose the rarest words, and
the list is short.

## Baseline implementation

[baseline.py](baseline.py) counts the differences of every window for every pattern.

## Optimized implementation

[optimized.py](optimized.py):

1. Notes the positions of the words that occur in any pattern, in one pass over the text.
2. For each pattern, takes the d + 1 places whose words are rarest in the text and computes the
   window start from each occurrence. A repeated start counts once.
3. Compares only those windows and keeps the ones with few enough differences.

If a pattern has no more than d words, a window without any shared word qualifies too. The positions
say nothing then, and every window is taken.

## Usage

```python
from velopt.indexing import find_similar_windows

text = "we meet on monday morning and we part on friday evening".split()
found = find_similar_windows(text, [["we", "meet", "on", "friday"]], max_differences=2)
assert [(hit.start, hit.differences) for hit in found] == [(0, 1), (6, 1)]
```

## Benchmark

```bash
velopt bench indexing.positional_windows --quick
```

Patterns are cut from a text and changed in up to three words, then searched with two allowed
differences by both ways. The lists must be equal.

## Time complexity

For n words, p patterns of m words and c windows that share a rare word: O(n + p × m log m + c × m)
instead of O(n × p × m).

## Space complexity

O(n) positions at most, only for words of the patterns.

## Trade-offs

- The more differences are allowed, the more common are the words that must be looked up. Close to
  the length of the pattern it becomes a full scan.
- Patterns made only of very common words name many windows.
- One short text and one pattern: the scan is as good.

## Limitations

- Results are the same as those of the full scan, in the same order: by pattern, then by start.
- Words are compared exactly. Fold case and punctuation before.
- `ValueError` is raised for an empty pattern and for a negative number of differences. A pattern
  longer than the text finds nothing.
- `words` must allow slicing (list or tuple). The function keeps no state; threads may call it.

## Tests

`tests/indexing/positional_windows` compares both ways on random texts of few different words for
all numbers of differences, covers the borders and repeated words, and counts the windows that are
compared.
