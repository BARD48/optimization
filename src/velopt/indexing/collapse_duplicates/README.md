# Collapse duplicates before the cut

`indexing.collapse_duplicates`

## Problem

An expensive stage, such as a model that reads passages, has room for the best k results only. The
same passage often exists several times: in two versions of a file, on a web page and in its
printout. The copies have the same score, stand next to each other, and take most of the places.

## When to use it

- Results come from sources that repeat each other.
- What follows is expensive or limited in the number or size of its inputs.
- It should stay known in which sources a text was found.

## Approach

Collapse equal texts before the cut and not after it. Each text takes one place, at the rank of its
best copy, and carries the list of its copies.

## Baseline implementation

[baseline.py](baseline.py) takes the first k results.

## Optimized implementation

[optimized.py](optimized.py):

1. White space is reduced to single blanks, accented letters are brought into one form, and a digest
   of 16 bytes is made of the result.
2. A new digest takes a place while there are any. A known one is added to the copies of its text.
3. The list is read to its end, because copies of a chosen text may stand far down.

## Usage

```python
from velopt.indexing import distinct_first_k

ranked = [("a.pdf", "Close the lid."), ("b.pdf", "Close  the lid."), ("c.pdf", "Open the lid.")]
found = distinct_first_k(ranked, 2, text=lambda item: item[1])
assert [one.item[0] for one in found] == ["a.pdf", "c.pdf"]
assert [source for source, _ in found[0].copies] == ["a.pdf", "b.pdf"]
```

## Benchmark

```bash
velopt bench indexing.collapse_duplicates --quick
```

Both ways fill twenty places for each query. The different texts of the usual way must be the first
ones of the other. `different_texts` against `places_used` shows how many places were wasted. The
time is only that of choosing; it is larger here and small against the stage that follows.

## Time complexity

O(n) in the number of characters of all candidates, against O(k) items for a plain cut.

## Space complexity

O(k) digests, and references to the copies of the chosen texts.

## Trade-offs

- It reads all candidates. Pass a list of reasonable length, such as a few times k.
- Without copies in the data, it only costs time.
- If copies are frequent, storing each text once is the better place to solve this.
- With fewer places taken by copies, results with lower scores come in. If only strong results
  should reach the next stage, apply a limit on the score as well.

## Limitations

- **Only exact copies are recognised.** One changed letter or date makes another text. Similar texts
  are left alone on purpose, because a small difference may be what matters.
- Case counts: "US" and "us" are different.
- The order given is the order kept. Sort by score before.
- Digests of 16 bytes are taken as equal texts; a collision by chance is not a practical concern.
- `ValueError` for a negative `k`. Exceptions of `text` are passed on. Safe for threads, since no
  state is kept.

## Tests

`tests/indexing/collapse_duplicates` compares with a slow comparison of all texts on random lists,
and covers copies behind the last place, white space, encodings of accents, case, empty texts, and
k different texts whenever they exist.
