# Label budget

`measurement.label_budget`

## Problem

A metrics library keeps one series for each different label value, for as long as the process lives.
Then a label carries a path, a user name or an error text, and a scanner asks for a hundred thousand
paths. The metric has become a leak, in the process and in the system that collects it.

## When to use it

- A label value comes from outside: paths, host names, clients, error messages, tenants.
- The set of values is small in normal times, but nobody guarantees it.
- Sums must stay right, even if the detail is lost.

## Approach

Give each label a budget. The first values get a place, every further one is counted as `other`, and
how often that happens is a figure of its own.

## Baseline implementation

[baseline.py](baseline.py) uses whatever comes as the label.

## Optimized implementation

[optimized.py](optimized.py):

1. A value that has a place is found in a set and returned at once, without a lock.
2. A new value takes the lock and gets a place while there are any.
3. When all are taken, the answer is `other` and `folded` grows by one.
4. Values are never removed: a label that appeared once must keep its meaning.

## Usage

```python
from collections import Counter

from velopt.measurement import LabelBudget

requests_by_path = Counter()
paths = LabelBudget(limit=3)
for known in ("/", "/search"):  # these have their place for sure
    paths.label(known)

for path in ("/", "/search", "/x1", "/x2", "/x3", "/"):
    requests_by_path[paths.label(path)] += 1
print(dict(requests_by_path), "folded:", paths.folded)
```

Use one budget for each label. With several labels, the number of series is the product of their
limits.

## Benchmark

```bash
velopt bench measurement.label_budget --quick
```

Requests for real pages are mixed with random paths. Totals, and the counts of all labels that have
a place, must be equal. `series` is what has to be kept.

## Time complexity

O(1) for each value. A surplus value takes a lock.

## Space complexity

O(limit), whatever comes in. Without a budget it is O(different values).

## Trade-offs

- First come, first served: junk that comes early takes places. Reserve the values that matter at
  start-up.
- It costs a set lookup for each observation. If the values come from a fixed list in your code, no
  budget is needed.
- To know which surplus values were frequent, count them with a sketch of fixed size, or look at the
  logs.

## Limitations

- Each process has its own budget, so two replicas may keep different values.
- A real value that is equal to the name for the rest is counted under it. Choose another `other`.
- Two spellings are two values. Normalise paths and names before you ask for a label.
- Safe for threads. `ValueError` for a limit below 1.
- A place is never freed. Where things come and go, such as tenants or workers, remove the series of
  those that no longer exist from your metrics library and start a new budget with the labels that
  remain; otherwise the dead ones fill it.
- `other` is the sum of many values. Leave it out where single values are compared, for example in a
  ranking or in the difference between the largest and the smallest.

## Tests

`tests/measurement/label_budget` checks the limit, that totals are preserved on random streams, the
reserved name, reservations, and that many threads never exceed the limit or lose a count.
