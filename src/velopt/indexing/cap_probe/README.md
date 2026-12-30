# Probe the cap first

`indexing.cap_probe`

## Problem

A search scores its candidates one by one, but only if they are not too many; with more than, say, a
thousand it switches to a coarser method. The usual code scores first and counts afterwards. In the
case that is too large anyway, it does the most work, and all of it for nothing.

## When to use it

- There is a cap on the candidates, and another path for the case that it is exceeded.
- Scoring a candidate costs more than reading its key.
- Candidates come one at a time: from an index, a cursor, a generator.

## Approach

Ask for one key more than the cap allows. If that extra key arrives, the cap is exceeded, whatever
the exact number may be. Then go straight to the other path. Otherwise all candidates are at hand,
and scoring starts.

## Baseline implementation

[baseline.py](baseline.py) scores every candidate, compares the number with the cap, and throws the
scores away if it is higher.

## Optimized implementation

[optimized.py](optimized.py) reads at most `cap + 1` keys. It returns the matches together with
`overflowed`, so the caller always knows which path answered. The extra key is never scored and
never dropped silently: it decides, and nothing else.

## Usage

```python
from velopt.indexing import matches_or_overflow


def newest():
    return [(99, 1.0)]


few = matches_or_overflow([1, 2], 3, score=lambda key: key / 2, on_overflow=newest)
assert few.matches == [(1, 0.5), (2, 1.0)] and not few.overflowed

many = matches_or_overflow(range(10**12), 3, score=float, on_overflow=newest)
assert many.matches == [(99, 1.0)] and many.overflowed
```

In SQL, `SELECT id ... LIMIT cap + 1` is the same probe.

## Benchmark

```bash
velopt bench indexing.cap_probe --quick
```

Four searches, two of which exceed the cap. Matches and flags must be equal; the number of scored
candidates is shown.

## Time complexity

O(cap) keys and at most `cap` scores, however many candidates exist. The baseline scores all n.

## Space complexity

O(cap) keys.

## Trade-offs

- If the cap is hardly ever exceeded, there is no gain, but no loss either: the keys are needed
  anyway.
- If the first `cap` candidates are good enough, do not switch at all; but then say that the answer
  is partial.
- For sources that must sort or count before the first key arrives, the probe does not avoid that
  work.

## Limitations

- Keys are counted as they come. If the source repeats keys, remove duplicates before, or they count
  towards the cap.
- `ValueError` is raised for a negative cap. A cap of 0 means: any candidate is too many.
- A generator passed as `keys` is left where it stopped. Close it if it holds a connection or a
  file.
- Exceptions from `keys`, `score` and `on_overflow` are passed on. There is no state.

## Tests

`tests/indexing/cap_probe` compares with scoring first for all sizes around the cap, and counts the
keys read and the candidates scored.
