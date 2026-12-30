# Split by root case

`measurement.split_by_root`

## Problem

A hundred questions become five hundred by rephrasing, translating and shortening them. A random
split puts one wording of a question into the tuning set and another one into the test set. The
test then rewards what was seen before, and the score falls apart on new questions.

## When to use it

- Cases were made from other cases, or several cases belong to one document, user or session.
- Settings are tuned on one part and judged on another.
- The collection grows, and old cases must stay on their side.

## Approach

Decide for the original and not for the case. A digest of the root gives a number between zero and
one, and the shares cut that range into splits. Relatives share the root, so they share the side.

## Baseline implementation

[baseline.py](baseline.py) shuffles all cases with a fixed seed and cuts the list.

## Optimized implementation

[optimized.py](optimized.py):

1. `assign_split` takes a digest of the root, and of a salt if there is one, as a number in [0, 1).
2. The name of the range it falls into is the split. No list, no state, no seed to keep.
3. The same root gives the same answer in every process and on every system.
4. `split_leaks` checks any finished split and names the roots that are on several sides.

## Usage

```python
from velopt.measurement import assign_split, split_leaks

cases = [
    {"root": "q1", "text": "When do you open?"},
    {"root": "q1", "text": "when do u open"},
    {"root": "q2", "text": "How do I return a parcel?"},
    {"root": "q3", "text": "Where is the next shop?"},
]
for case in cases:
    case["split"] = assign_split(case["root"], {"tune": 0.7, "test": 0.3})
    print(case["split"], "-", case["text"])

assert not split_leaks((case["root"], case["split"]) for case in cases)
```

## Benchmark

```bash
velopt bench measurement.split_by_root --quick
```

Questions with one to six wordings, split before and after some are added. Both ways must place
every case once and test about a fifth. `questions_on_both_sides` and `cases_that_moved` show the
leaks.

## Time complexity

O(length of the root) for each case.

## Space complexity

O(1) for a split, O(roots) for the check.

## Trade-offs

- The shares are met on average over *roots*. With few roots, or a few that have very many
  variants, the sets can come out far from the wanted sizes. Look at the counts.
- It does not balance topics or difficulty. Split each group by itself if that matters.
- For cases that are truly independent a random split is as good, but it changes when cases are
  added.

## Limitations

- **The root must be right.** Two originals that say the same in other words are two roots, and
  nothing here notices. Look for near duplicates before splitting.
- Changing the salt, the names' order or the shares moves cases. Write them down next to the
  results.
- After tuning on the test set for a while it is no test set any more, however it was split.
- `TypeError` for a root that is not a string, `ValueError` for an empty one and for shares that are
  not positive or do not add up to one.
- Pure functions; safe for threads.

## Tests

`tests/measurement/split_by_root` checks fixed answers for known roots, shares over many roots,
stability when cases are added and when shares move, salts, the leak check and refused input.
