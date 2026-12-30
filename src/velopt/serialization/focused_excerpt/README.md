# Excerpt around the matches

`serialization.focused_excerpt`

## Problem

A search has found a long text, but there is room for a few hundred characters only: in a list of
results, or in the input of a model that is paid by length. The usual cut shows the beginning, which
seldom is the place the text was found for.

## When to use it

- Texts are much longer than the room for them.
- It is known which words the reader is looking for.
- The reader must be able to see that something was left out, and to find the place in the original.

## Approach

Look for the words, and spend the same number of characters on a few windows around them. Choose the
windows so that as many different words as possible are seen. Cut between words and mark the gaps.

## Baseline implementation

[baseline.py](baseline.py) takes the first characters and appends a mark.

## Optimized implementation

[optimized.py](optimized.py):

1. The text and the words are folded: no case, no accents. Folding can change the length of a text,
   as `ß` becomes `ss`, so the place in the original is kept for each folded letter.
2. All words of the text that begin with a wanted word are found.
3. The characters that are left after the marks are divided between the windows. A window of this
   size slides over the matches, and the position with the most words not shown so far wins. This is
   repeated for each window.
4. If there are fewer places than windows, or a window is too small for the words in it, the same is
   done with fewer and larger windows.
5. The borders move inwards to the next gap between words, never across a match. Windows that touch
   become one, and marks are set where something is missing.

## Usage

```python
from velopt.serialization import excerpt

text = "Welcome to our shop. " * 20 + "The café opens at nine. " + "See you soon. " * 20
found = excerpt(text, "cafe opens", budget=60)
assert "The café opens at nine." in found.text and len(found.text) <= 60
assert found.text.startswith("... ") and found.text.endswith(" ...")
start, end = found.spans[0]
assert text[start:end] in found.text
```

| Argument | Meaning |
|---|---|
| `words` | a string, which is split into words, or the wanted words and phrases |
| `budget` | the most characters to return, marks included |
| `windows` | how many places are shown at most; default 3 |
| `mark` | what stands for a gap; default `" ... "` |

## Benchmark

```bash
velopt bench serialization.focused_excerpt --quick
```

Three made-up names stand anywhere in long texts. Both ways must keep to the limit and show true
parts of the text. `wanted_words_seen` is the point; the time is that of a search through the whole
text, which a plain cut does not need.

## Time complexity

O(n) for a text of n characters, and O(w × m) for w windows and m matches. The cut is O(budget).

## Space complexity

O(n) for the folded text, and with letters that change their length a list of n places.

## Trade-offs

- It reads the whole text. For thousands of long texts at once, find the places with an index that
  stores positions.
- Several windows show more places and less around each. With `windows=1` there is one longer
  passage, which is easier to read.
- Where the beginning says what a text is about, show a title along with the excerpt.

## Limitations

- Words match by their beginning only: "clean" finds "cleaning", "cleaned" does not find "clean".
  Very short words match too much; leave them out.
- Languages that are written without spaces are matched only at the beginning of a run of letters.
- The size is counted in characters, not in bytes or tokens.
- A single word that is longer than the whole room is cut.
- `matched` is `False` if no word was found and the beginning is shown.
- `ValueError` for `windows` below 1 and a `budget` that has no room for more than two marks.
- No state is kept, so threads may call it at the same time.

## Tests

`tests/serialization/focused_excerpt` checks on random texts that the limit holds, that the parts
and marks are exactly what the offsets say and that no word is cut, and covers letters that change
their length, accents written as separate characters, joined windows, the choice of windows, texts
without a match, and tiny limits.
