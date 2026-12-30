# Counting underfilled searches

`measurement.underfill_counter`

## Problem

Ten results are asked for and three come back. Perhaps there are only three. Perhaps the index
picked its candidates first and the filter then threw most of them away, although hundreds of rows
match. Nothing fails, nothing is logged, and the answer is just worse.

## When to use it

- An approximate index (vectors, full text) is combined with filters: tenant, permission, date.
- Results pass through a later step that removes some: duplicates, access checks, a score limit.
- The setting for the number of candidates must be chosen from facts.

## Approach

Compare the number returned with the number asked for. For a sample of the short searches, count the
matches exactly, and only as far as the number asked for. That separates searches that left something
out from sets that are really small.

## Baseline implementation

[baseline.py](baseline.py) counts searches that return nothing at all, the usual alarm.

## Optimized implementation

[optimized.py](optimized.py):

1. A search with enough results costs one comparison and two additions.
2. The first short search is checked, and then each `sample`-th one, at most `max_checks` in
   `per_seconds`. What is left out is counted as skipped.
3. The check receives the number asked for as its limit, so it can stop there.
4. `underfilled_estimate` carries the share found in the sample over to all short searches.
5. The counter gets only numbers. It cannot change a result, and an error in a check is counted, not
   raised.

## Usage

```python
from velopt.measurement import UnderfillCounter

rows = [{"group": "a" if n % 50 else "b", "n": n} for n in range(1000)]
counter = UnderfillCounter(sample=10, max_checks=5, per_seconds=60)


def search(group, limit):
    candidates = rows[:100]  # the index chooses before it filters
    found = [row for row in candidates if row["group"] == group][:limit]

    def count_matches(enough):
        return min(enough, sum(row["group"] == group for row in rows))

    counter.record(limit, len(found), count_matches)
    return found


print(len(search("a", 10)), len(search("b", 10)))
report = counter.report()
print(report.short, report.underfilled, report.missing, report.underfilled_estimate)
```

In SQL the exact count is `SELECT count(*) FROM (SELECT 1 FROM t WHERE ... LIMIT :enough) AS m`. For
asynchronous code, or to check later in the background, use the two halves of `record`:

```python
if counter.due(10, 3):
    matches = 7  # await the exact count here; None if it failed
    counter.checked(10, 3, matches)
```

## Benchmark

```bash
velopt bench measurement.underfill_counter --quick
```

An index that filters late answers the same queries with an alarm for empty results, with one check
in ten and with every check. `underfilled` is the true number, `counted` what each way has noticed.

## Time complexity

O(1) for each search, plus one exact count for every `sample`-th short search, up to the limit.

## Space complexity

O(1).

## Trade-offs

- An exact count can be as slow as a full scan when there are few matches, because it does not reach
  its limit. That is why checks are sampled and limited. Give the query a time limit of its own.
- `record` runs the check in the caller's thread, so that one search is slower. Use `due` and `checked`
  to do it elsewhere.
- If the index filters first, or searches again with more candidates until enough are found, there is
  nothing to count.

## Limitations

- The estimate is a guess from a sample. If the first of each ten short searches differs from the
  others, for example with a regular load, it is wrong; use another `sample`.
- It counts results, not their quality: ten results that are not the best ten look complete.
- Rows that change between the search and the count are judged by the later state.
- The filter of the count must be the same as that of the search.
- `ValueError` for impossible settings. Safe for threads; the check runs outside the lock.

## Tests

`tests/measurement/underfill_counter` covers full, short and small sets, the limit of the count,
sampling, the limit per time on a clock of its own, failing checks, the estimate against the
truth, and threads.
