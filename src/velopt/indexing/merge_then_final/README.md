# Merge first, score once

`indexing.merge_then_final`

## Problem

A request with several parts, such as a question about two things, is searched part by part. Each
search runs the whole pipeline, including its costly last stage, for example a model that judges
each candidate. Then the partial results are merged, and the last stage runs again to order them.
Candidates that several parts have found are judged several times.

## When to use it

- Finding candidates is cheap, and judging them is not.
- The judgement is about the whole request, not about a single part.

## Approach

Run only the cheap stage for each part. Merge the candidates, each one once, and give them to the
costly stage together. If there are too many, reserve some places for each part.

## Baseline implementation

[baseline.py](baseline.py) does a complete search for each part, keeps the best k of each, and
scores the merged list again.

## Optimized implementation

[optimized.py](optimized.py):

1. `gather(part)` returns the candidates of a part, best first.
2. The merged order takes the first `per_part` candidates of every part, then the remaining ones
   rank by rank. A candidate that was found before takes no second place.
3. If `max_final` is given, the merged list is cut there. Since the reserved ones come first, no
   part is crowded out.
4. `final` is called once, and the best k are returned.

## Usage

```python
from velopt.indexing import search_parts

found = {"red": ["rose", "brick"], "sweet": ["cake", "rose"]}
worth = {"rose": 3.0, "brick": 1.0, "cake": 2.0}
judged = []


def final(candidates):
    judged.extend(candidates)
    return [worth[candidate] for candidate in candidates]


result = search_parts(["red", "sweet"], found.__getitem__, final, k=2)
assert result.hits == [("rose", 3.0), ("cake", 2.0)]
assert sorted(judged) == ["brick", "cake", "rose"]
```

| Argument | Meaning |
|---|---|
| `max_final` | how many candidates may reach the final stage; default: all |
| `per_part` | how many places each part has for certain; default 1 |

## Benchmark

```bash
velopt bench indexing.merge_then_final --quick
```

Requests of four parts, with a comparison of long vectors as the final stage. Both ways must return
the same hits with the same scores: a candidate that is among the best k of all is also among the
best k of the part that found it. `final_items` counts the candidates that were scored.

## Time complexity

One final stage over the union of the candidates, against one for each part and one more. Merging is
O(c) for c candidates in all lists.

## Space complexity

O(c).

## Trade-offs

- If the parts find different things and the lists are short, only the last extra stage is saved.
- One large final stage can be slower than several small ones that run at the same time, if the
  stage has a limit for the size of a batch.
- With `max_final`, candidates are left out by rank alone. `left_out` tells how many.
- If a final score only makes sense for one part, the parts are separate requests. Keep them apart.

## Limitations

- The parts are gathered one after the other. If `gather` waits for a service, collect the lists
  concurrently and pass `lists.__getitem__`.
- Candidates must be hashable, and the same thing must have the same identity in every part.
- Equal scores stay in the order of merging, which depends on the order of the parts.
- `ValueError` for a negative `k`, `per_part` below 1, a `max_final` without room for each part's
  minimum, a wrong number of scores, and NaN. Exceptions of both stages are passed on.
- No state is kept, so threads may call it at the same time if the two stages allow it.

## Tests

`tests/indexing/merge_then_final` compares both ways on random lists, checks that the final stage
gets the union and each candidate once, that no part is crowded out under a limit, and the errors.
