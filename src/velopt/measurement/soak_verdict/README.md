# Verdict on growth in a long run

`measurement.soak_verdict`

## Problem

A service ran for a night, and the last memory sample is higher than the first. Is that a leak? The
difference depends on where in a load cycle the two samples fell, it includes the warm-up, and one
late cache fill looks the same as steady growth. The opposite happens as well: a real leak hides
under the ups and downs of the load.

## When to use it

- After a soak test, to pass or fail on memory, handles, threads or connections.
- On samples of a running service, with a growth per hour that you decided to accept.
- When "it looks flat" has to become a rule that a pipeline can apply.

## Approach

Cut off the warm-up. Reduce every stretch of the run to its low level, because that is what remains
when the load has nothing to do. Take the median of the slopes between all pairs of levels
(Theil-Sen), which a few odd levels cannot bend, and its interval. If the interval does not decide
about the tolerance, say so.

## Baseline implementation

[baseline.py](baseline.py) compares the last sample with the first.

## Optimized implementation

[optimized.py](optimized.py):

1. Leaves out missing samples and the first part of the time.
2. Takes the median of each idle stretch you name, or the low end of twelve windows of equal length.
3. Looks for one jump that is more than three times larger than every other change. It is reported
   as `step`, and the growth is judged without it.
4. Calculates the median slope and an interval of about 95 % from the ranks of the slopes.
5. Decides: `growing` when the slope is above the tolerance and surely positive, `flat` when the
   whole interval is within it, `step` when only the jump is left, else `undecided`.

## Usage

```python
from velopt.measurement import assess_growth

# One sample a minute for four hours: 300 MiB, a tooth of 20 MiB, and 6 MiB an hour that leak.
samples = [
    (minute * 60.0, 300 + 20 * (minute % 13) / 13 + 6 * minute / 60) for minute in range(240)
]
verdict = assess_growth(samples, tolerance_per_hour=2.0)
print(verdict.kind, "-", verdict.reason)
```

Know the idle stretches? Pass `idle=[(start, end), ...]` in seconds.

## Benchmark

```bash
velopt bench measurement.soak_verdict --quick
```

Made-up runs with a known answer: clean ones, a warm-up, a saw-tooth, a leak below a saw-tooth, and
one late step. Both variants must be right about the clean ones; `wrong` counts all mistakes.

## Time complexity

O(n log n) for n samples, plus O(levels²) for the slopes between all pairs.

## Space complexity

O(n) for the samples of a window, plus O(levels²).

## Trade-offs

- It needs a run that is long compared with the cycles of the load. A window should hold at least
  one whole cycle.
- A strict tolerance on a noisy figure gives `undecided`. That is an answer: run longer or measure
  while idle.
- For a run of a few minutes nothing helps; count allocations instead
  (`measurement.allocation_profile`).

## Limitations

- Two or more steps count as growth, because they cannot be told from it.
- A step is found between two levels. One that happens during the warm-up is not seen at all.
- Growth that began just before the end moves too few levels to be found.
- The interval assumes levels that do not depend on one another; slow waves make it too narrow.
- `ValueError` for samples out of order, a negative tolerance, a share outside of 0 to 1, or fewer
  than six windows. Too few samples give `undecided`, not an error.
- A pure function: safe in any thread.

## Tests

`tests/measurement/soak_verdict` judges made-up runs of every kind over many seeds, checks the step
size, idle stretches, missing samples, short and noisy runs, and the arguments.
