# Speed of the machine as a covariate

`measurement.speed_covariate`

## Problem

A laptop warms up, or another tenant takes the processor, and the speed changes while two variants
are measured. Running them in turns still leaves one with more of the slow runs. Throwing the
drifted runs away can leave nothing to compare.

## When to use it

- The effective speed can be recorded for every run: the clock of the processor, or the time of a
  small fixed piece of work (`measurement.reference_work`).
- The variant cannot change that speed.
- The measure depends on the speed: times do, counts of calls or bytes do not.

## Approach

Do not discard, account. Fit one line through the logarithms of all runs,
`log measure = a + b * log speed + effect * variant`, and read the effect at equal speed.

## Baseline implementation

[baseline.py](baseline.py) drops the runs whose speed is far from the usual one and divides the
medians.

## Optimized implementation

[optimized.py](optimized.py), the function `adjust_for_speed`:

1. Fits the line by least squares. With blocks or pairs, each block has a level of its own.
2. Gives the raw ratio, the corrected one, an interval for it (Student's t), the exponent `b` and
   the share of the spread that the speed accounts for.
3. Permutes the labels of the variants over the runs, inside of blocks, and counts how often the
   effect is as clear as the observed one: all labellings if they are few, else a seeded sample.
4. Claims `lower` or `higher` only if the interval excludes a ratio of 1.
5. Says `undecided` when speed and variant cannot be told apart, or the runs are too few.
6. Warns when the speed differs between the variants, and when their speeds do not overlap.

## Usage

```python
from velopt.measurement import SpeedRun, adjust_for_speed

runs = [
    SpeedRun("old", 10.1, 3.0), SpeedRun("new", 11.0, 2.7), SpeedRun("new", 10.4, 2.9),
    SpeedRun("old", 10.0, 3.0), SpeedRun("old", 10.8, 2.8), SpeedRun("new", 11.3, 2.65),
    SpeedRun("new", 10.1, 3.0), SpeedRun("old", 11.1, 2.72),
]  # fmt: skip
found = adjust_for_speed(runs, reference="old", candidate="new")
print(f"raw {found.raw:.3f}, corrected {found.ratio:.3f} [{found.low:.3f}, {found.high:.3f}]")
print(found.verdict, found.warnings)
```

| Field | Meaning |
|---|---|
| `raw` | candidate over reference as measured (geometric means) |
| `ratio`, `low`, `high` | the same at equal speed, with its interval; `None` if undecidable |
| `exponent` | `b`; near -1 for a time that goes with 1 / speed |
| `p` | from the permutations |
| `speed_ratio` | speed during the candidate's runs over that during the reference's |

## Benchmark

```bash
velopt bench measurement.speed_covariate --quick
```

Simulated comparisons of two equal variants, on a steady machine and on ones that lose speed while
the second is measured. `answered` counts the comparisons that gave a figure, `mean_error_pct` its
distance from the truth.

## Time complexity

O(runs × permutations).

## Space complexity

O(runs), plus the labellings of each block when all of them are listed.

## Trade-offs

- The speed has to be recorded, which costs a little in every run.
- On a steady machine the correction brings little, and the fitted `b` uses up one run's worth of
  information.
- With few runs the interval is wide. That is the honest answer.

## Limitations

- **The variant must not cause the speed.** If the candidate uses more processors and the clock
  falls, or its own work slows the reference piece measured beside it, the correction removes a
  real effect. The warning about differing speed cannot tell this from drift; look at `raw`.
- **Errors in the speed readings weaken the correction.** A noisy reading makes `b` too small, part
  of the drift stays in the result, and false claims become more frequent than the confidence says.
  This matters most when the speed drifts against one variant. Read the speed during the run, from
  a source much steadier than the drift.
- One exponent is assumed for both variants and all runs. A variant that waits for a disk goes with
  the processor's clock differently from one that computes.
- A speed that changes inside of a run is only seen as its average.
- The interval assumes independent, roughly bell-shaped noise in the logarithms.
- The permutations test the labelling. With fewer than about twenty possible labellings `p` cannot
  become small. It can disagree with the interval near the bound; the verdict follows the interval.
- `ValueError` for figures that are not positive and finite, a third variant, fewer than three runs
  of one, or blocks on only some runs. A pure function; safe for threads.

## Tests

`tests/measurement/speed_covariate` compares the fit with plain least squares and the quantiles
with a table, checks on many seeds how often the interval holds the truth and how often a
difference is claimed where none is, shows that a drift against one variant is taken out and that
noisy speed readings take it out only in part, and covers degenerate designs and wrong input.
