# Widen a filtered search

`indexing.widening_fetch`

## Problem

A ranked source returns the best rows, and a filter it does not know (permissions, freshness,
language) removes some of them afterwards. Asking for exactly k rows leaves too few. Asking for
three times as many works until the filter is strict, and then results are missing without notice.

## When to use it

- The filter cannot be given to the source, or the source handles it badly.
- How much the filter removes differs from one search to the next.
- The source can continue where it stopped.

## Approach

Start with a small page. If too few rows pass, continue behind the last row with a larger page, and
so on until k rows have passed, the source is at its end, or a cap is reached. Say which of the
three it was.

## Baseline implementation

[baseline.py](baseline.py) has the two usual ways. `filter_everything` reads the whole source and is
always right. `fixed_overfetch` asks once for a fixed multiple of k and may come up short.

## Optimized implementation

[optimized.py](optimized.py) repeats three steps:

1. Fetch the next page, starting at the cursor of the last one. No row is fetched twice.
2. Keep the rows that pass, in their order.
3. Stop with `enough`, `exhausted` or `capped`; otherwise make the next page `growth` times as long.

Because pages grow geometrically, a strict filter needs only a few more calls, and at most about
`growth` times as many rows as necessary are read.

## Usage

```python
from velopt.indexing import first_k_matching

rows = list(range(100))


def fetch(after, limit):
    start = after or 0
    end = start + limit
    return rows[start:end], end if end < len(rows) else None


found = first_k_matching(fetch, lambda row: row % 9 == 8, k=3)
assert found.items == [8, 17, 26] and found.ending == "enough"
assert first_k_matching(fetch, lambda row: row > 97, k=3).ending == "exhausted"
```

In SQL, a cursor of score and id becomes `WHERE (score, id) < (%s, %s) ORDER BY score DESC, id DESC
LIMIT %s`.

## Benchmark

```bash
velopt bench indexing.widening_fetch --quick
```

Ten results for each of three filters that pass a half, a twentieth and a two-hundredth of the rows.
The figures that matter are rows fetched and items missing, not the time: the source here is in
memory. A search that says it was capped must have found the right first items.

## Time complexity

If the k-th match is at rank r, O(log(r / first)) fetches and less than about `growth` × r + `first`
rows. Filtering everything reads all n rows.

## Space complexity

One page and the results.

## Trade-offs

- Each widening is another round trip. If you know that the filter is strict, set `first` higher.
- If the filter removes nearly everything, the cap or the whole source is read. An index that knows
  the filter is the real solution then.
- A lax filter and a fixed multiple of k need one call; so does this in most cases.

## Limitations

- **The cursor must be a definite place in a total order.** With the score alone, rows with equal
  scores are repeated or lost. An offset is a definite place only while the source does not change.
- `capped` means that more matches may exist. Do not show such an answer as complete.
- The source must not return more rows than were asked for; that raises `ValueError`, as do a
  negative k and values below one for `first`, `growth` and `cap`. Shorter pages are fine, also
  empty ones; the cap counts rows asked for, so the loop always ends.
- Exceptions from the source or the filter are passed on. No state is kept between calls.

## Tests

`tests/indexing/widening_fetch` compares with filtering everything on random sources with equal
scores and short pages, and checks the caps, the three endings and that no row is fetched twice.
