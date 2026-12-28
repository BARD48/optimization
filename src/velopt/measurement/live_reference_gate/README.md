# Live reference for a gate

`measurement.live_reference_gate`

## Problem

A build stops when the score falls below 0.82. The number was right on the day it was written. Then
the test data grows harder and every change fails, until somebody lowers the floor; or it grows
easier, and a change that loses four points passes.

## When to use it

- A score or a cost decides automatically whether a change may go in.
- The level depends on data, machine, load or a remote service, all of which move.
- The old version can still be run next to the new one.

## Approach

Run the reference and the candidate in the same session, in turns, and judge the difference. Let the
reference run twice per round: the difference between its own two runs is the noise of this session,
and the tolerance follows from it. If the noise is too large to see the loss that matters, say so.

## Baseline implementation

[baseline.py](baseline.py) compares the candidate's mean with a stored floor.

## Optimized implementation

[optimized.py](optimized.py), the function `gate_against_reference`:

1. Each round runs reference, candidate, reference, in an order that changes from round to round.
2. The loss is the mean difference between the candidate and the mean of its two neighbours.
3. The variance of the reference comes from its pairs. A t quantile turns it into the tolerance that
   belongs to the accepted share of false alarms.
4. `fail` if the loss exceeds the tolerance. Otherwise `undecided` if a loss of `must_see` could
   have been missed, else `pass`.

## Usage

```python
import random

from velopt.measurement import gate_against_reference

noise = random.Random(1)


def old_version():  # run it once and return its score
    return 0.78 + noise.gauss(0, 0.004)


def new_version():
    return 0.79 + noise.gauss(0, 0.004)


result = gate_against_reference(old_version, new_version, must_see=0.02)
print(result.verdict, "-", result.reason)
print(f"level today {result.level:.2f}, loss {result.loss:+.3f}")
```

| Argument | Meaning |
|---|---|
| `must_see` | the smallest loss that must not get through |
| `rounds` | runs of the candidate; the reference runs twice as often |
| `false_alarm` | accepted probability that a harmless change fails |
| `higher_is_better` | `False` for costs |

## Benchmark

```bash
velopt bench measurement.live_reference_gate --quick
```

Made-up sessions with a known loss. While the level is that of the first day, both gates must say
the same, except for a few false alarms: the live gate is told to allow one in a thousand.
`wrong_verdicts` counts the errors after the level has moved.

## Time complexity

`3 * rounds` runs.

## Space complexity

O(`rounds`).

## Trade-offs

- It costs three runs where the stored floor costs one, and the old version has to be kept runnable.
- A slow decline passes: each change is compared with the one before. Compare with a fixed old
  version now and then.
- A small loss that is clearly not noise fails too, even below `must_see`. Decide such cases by
  hand.
- When runs are perfectly repeatable, one run of each is enough.

## Limitations

- The candidate is assumed to be as noisy as the reference. A much noisier one fails more often than
  `false_alarm` says.
- The runs of a session should be independent. A cache that the first run warms for the others
  breaks that; the changing order only softens it.
- The tolerance is made for noise that is roughly bell-shaped. Single wild runs widen it, and the
  answer becomes `undecided`.
- `undecided` is not a pass. Give it its own exit code, see `measurement.fail_closed_gate`.
- `ValueError` for fewer than 6 rounds and impossible arguments. Errors of the two versions are
  passed on. Scores that are not finite give `undecided`.

## Tests

`tests/measurement/live_reference_gate` checks the share of false alarms and of missed losses over
thousands of seeded sessions, the t quantiles against a table, and covers drift, costs, noise that
is too large, perfect repeatability and wrong arguments.
