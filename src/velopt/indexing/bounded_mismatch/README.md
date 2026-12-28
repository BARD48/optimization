# Mismatch count with a limit

`indexing.bounded_mismatch`

## Problem

"Do these two differ in at most eight places?" is answered by counting all differences. For two
sequences that have nothing in common the answer is clear after nine elements, and the count goes
on to the end.

## When to use it

- Only yes or no is needed, not the number.
- Most pairs are far beyond the limit, as when a fingerprint is compared with a whole collection.
- The sequences are clearly longer than the limit.

## Approach

Stop at the first mismatch that is one too many. Elements that one sequence has more than the other
are mismatches from the start, so very different lengths need no comparison at all.

## Baseline implementation

[baseline.py](baseline.py) adds up all differences with `sum(map(ne, a, b))`, which is already the
fast way to count in Python.

## Optimized implementation

[optimized.py](optimized.py) subtracts the difference in length from the limit and gives up if
nothing is left. Then it chains three iterators: `map` compares, `filter` keeps the mismatches, and
`islice` skips as many as are allowed. If another one comes, the answer is no. The loop runs inside
the interpreter's C code, and nothing is read after the decision.

## Usage

```python
from velopt.indexing import within_mismatches

assert within_mismatches("karolin", "kathrin", 3)
assert not within_mismatches("karolin", "kathrin", 2)
assert within_mismatches([1, 2, 3], [1, 2, 3, 4], 1)  # the 4 counts as a mismatch
```

## Benchmark

```bash
velopt bench indexing.bounded_mismatch --quick
```

Pairs of 256 bytes with a limit of 8. In `small`, `medium` and `large` one pair in ten is a near
copy. In `near_copies` all are, which is the worst case: nearly every pair must be read to its end.

## Time complexity

O(p), where p is the place of the mismatch that decides; O(n) if the sequences are within the limit.

## Space complexity

O(1).

## Trade-offs

- When most pairs are within the limit, everything is read, and the longer chain of iterators costs
  a little more than the plain sum.
- Sequences shorter than about the limit: nothing to save.
- For bit strings, `(a ^ b).bit_count()` on integers is far quicker than any loop over elements.

## Limitations

- This is a comparison place by place. One inserted element shifts all that follow and makes them
  mismatches; use an edit distance if that matters.
- `ValueError` is raised for a negative limit. Both arguments need a length.
- Elements are compared with `!=`; an exception from there is passed on.
- There is no state; threads may call it.

## Tests

`tests/indexing/bounded_mismatch` compares both ways for every limit on random sequences of equal
and unequal length, and counts the elements that are compared.
