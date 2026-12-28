# Retry with a change

`reliability.changed_retry`

## Problem

A run gives a bad result: a text that repeats itself, a table with broken rows, an iteration that
does not converge. It is tried again with the same input and the same settings, and since nothing
in it is random, it fails again in the same way.

## When to use it

- The failure belongs to the input and the settings, not to the moment.
- It can be recognised by looking at the result.
- There is a setting that is known to help in such cases, although it is not the best one in general.

## Approach

Try once more, with one setting changed. Count the signs of failure in both results and keep the
better one, whichever it is.

## Baseline implementation

[baseline.py](baseline.py) runs the same again and takes what comes.

## Optimized implementation

[optimized.py](optimized.py):

1. `signals(result)` counts what is wrong. With no more than `acceptable` signals the first result
   is returned and nothing else happens.
2. Otherwise `run` is called a second time with the one setting in `change` replaced. A change of
   several settings, of an unknown one or to the same value is refused before the first run.
3. The result with fewer signals is kept. On a tie it is the first, because it was made with the
   settings that are better in general.
4. An exception is worse than any result. If both runs raise one, the first is raised.
5. There is never a third run.

## Usage

```python
from velopt.reliability import retry_with_change


def split(line, separator):
    return [cell.strip() for cell in line.split(separator)]


def missing_cells(cells):
    return max(0, 3 - len(cells))


kept = retry_with_change(
    lambda separator: split("bread; 2; 3.50", separator),
    {"separator": ","},
    change={"separator": ";"},
    signals=missing_cells,
)
print(kept.value, "changed:", kept.changed, "runs:", kept.runs)
```

`retry_with_change_async` does the same for coroutine functions.

## Benchmark

```bash
velopt bench reliability.changed_retry --quick
```

Newton's method on many functions, some of which cannot be solved from the usual start. Every root
found by the baseline has to be found by the other variant too. Compare how many stay unsolved; the
number of runs is nearly the same.

## Time complexity

One or two runs, and `signals` for each result.

## Space complexity

Both results are in memory until one is chosen.

## Trade-offs

- For failures that pass by themselves, such as a lost connection, repeat the same after a pause:
  `reliability.retry_policy`.
- A second run costs as much as the first. If many inputs need it, choose the setting from the
  input beforehand.
- The counting decides. If it misses a kind of failure, a bad result is returned as a good one.

## Limitations

- `run` gets its settings by name. Settings are compared with `==`; do not use arrays as values.
- The first run must not have effects that a second one repeats.
- An error of `signals`, and a count that is negative or not a number (`ValueError`), are raised and
  lead to no second run.
- Cancellation and `KeyboardInterrupt` are passed on at once.
- Without state; as safe in threads as `run` is.

## Tests

`tests/reliability/changed_retry` covers better, worse and equal second results, exceptions in
either or both runs, wrong changes, errors of the counting, interruption and cancellation, for both
functions.
