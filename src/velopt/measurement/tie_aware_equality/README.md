# Equality of rankings with ties

`measurement.tie_aware_equality`

## Problem

A search was rewritten and must return the same. The test compares the two lists and fails: rows
with equal scores come in another order, and at the limit another one of them made it into the
list. Both answers are right. After ten false alarms the test compares sets, and then it does not
notice rows at the wrong rank.

## When to use it

- A new query, index or library must return the same ranking as the old one.
- Scores repeat: counts, dates, rounded or quantised values.
- The order of equal scores is not promised to anybody.

## Approach

Rows with equal scores form a group. Compare group by group: the same members, with the same scores,
at the same ranks. The group that the limit cuts need not be complete, but whatever is there must
belong to it.

## Baseline implementation

[baseline.py](baseline.py) compares the lists.

## Optimized implementation

[optimized.py](optimized.py), the function `same_ranking`:

1. Refuses ids that occur twice, scores that are no numbers, and an expected list out of order.
2. Cuts the expected ranking into groups of neighbouring scores within `tolerance`.
3. Every row of the other ranking must be a member of the group at its rank and have its score.
   Because ids are unique and the lengths are equal, the groups are then the same.
4. At the limit, the expected ranking may be longer. Then the cut group is known completely, and the
   rows must come from it. If it was cut as well, unknown rows with a fitting score are accepted and
   listed in `unproven`.
5. The first difference is explained with rank and ids.

## Usage

```python
from velopt.measurement import same_ranking

expected = [("a", 0.9), ("b", 0.7), ("c", 0.7), ("d", 0.5), ("e", 0.5)]

print(bool(same_ranking(expected, [("a", 0.9), ("c", 0.7), ("b", 0.7), ("e", 0.5)], limit=4)))

match = same_ranking(expected, [("a", 0.9), ("b", 0.7), ("d", 0.5), ("e", 0.5)], limit=4)
print(match.same, "-", match.reason)
```

In a test, write `assert same_ranking(...)`; the reason is part of the shown value.

| Argument | Meaning |
|---|---|
| `limit` | the other ranking holds only the first rows; give more rows as `expected` |
| `tolerance` | how far equal scores may be apart, in a list and between the lists |

## Benchmark

```bash
velopt bench measurement.tie_aware_equality --quick
```

Rankings without ties, with ties in another order, and with an intruder. Both ways must accept the
first and refuse the last; `false_alarms` counts right rankings that were refused.

## Time complexity

O(n) for n rows.

## Space complexity

O(n).

## Trade-offs

- If the order of ties matters to a reader, for example across pages, make it part of the query and
  compare lists.
- A large `tolerance` joins neighbouring scores into long chains and hides real differences. Use a
  few steps of the number format.
- It says whether two rankings are the same, not how close they are.

## Limitations

- With `limit`, an `expected` list that is longer than the limit has to reach the end of the group
  at the cut. A right row beyond its end would be called wrong.
- **`unproven` rows were accepted by score alone.** Look at them, or ask for more expected rows.
- `ValueError` for duplicate ids, scores that are not finite, an expected ranking out of order, and
  a negative limit or tolerance.
- Ids must be hashable. A pure function; safe for threads.

## Tests

`tests/measurement/tie_aware_equality` shuffles seeded ties, plants every kind of error, and covers
the cut group, tolerance, both directions, empty rankings and refused input.
