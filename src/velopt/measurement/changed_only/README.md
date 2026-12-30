# Score only what changed

`measurement.changed_only`

## Problem

A new last step corrects one answer in twenty. All answers of both versions are given to a scorer:
a model, a person, a long test. The scorer never gives quite the same score twice, so the nineteen
untouched answers differ too, and their noise is larger than the effect of the step.

## When to use it

- Two versions differ in a late step that leaves most outputs as they were.
- The scorer is noisy, slow or costs money.
- The outputs of both versions are at hand for the same cases.

## Approach

An output that is the same in both versions has a difference of zero, whatever the scorer would say.
Find the outputs that changed, score each of them before and after, and count the others as zero.

## Baseline implementation

[baseline.py](baseline.py) scores all outputs of both versions and subtracts the means.

## Optimized implementation

[optimized.py](optimized.py), the function `compare_changed`:

1. Checks that both versions have the same cases.
2. Leaves out every case whose output is the `same`.
3. Scores the others twice, before and after, right after each other and in changing order, so that
   a scorer that drifts does not favour a side.
4. Reports the mean over *all* cases, the mean where something changed, the share of changed
   outputs, and how many became better and worse.

## Usage

```python
from velopt.measurement import compare_changed

before = {"q1": "42", "q2": "about 7", "q3": "yes", "q4": "no"}
after = {"q1": "42", "q2": "7", "q3": "yes", "q4": "no"}


def score(case, answer):  # in real life a model or a person
    return 0.0 if "about" in answer else 1.0


result = compare_changed(before, after, score)
print(f"changed {result.share_changed:.0%}, {result.scorer_calls} scores asked for")
print(f"effect on all {result.mean_difference:+.2f}, where changed {result.mean_when_changed:+.2f}")
```

## Benchmark

```bash
velopt bench measurement.changed_only --quick
```

A made-up step that changes one output in twelve. With a scorer that never errs both ways must find
the same effect. `error_pct_of_effect` shows how far each is typically off with a noisy one, over
several comparisons, `scorer_calls` what one comparison costs.

## Time complexity

O(n) comparisons and two scores for each changed output.

## Space complexity

O(changed outputs).

## Trade-offs

- If a step changes nearly everything, nothing is saved. `share_changed` tells.
- The absolute level of the score is not measured. Score a full version now and then.
- With few changed outputs the effect rests on few cases, however little noise there is. Look at
  them one by one.

## Limitations

- **Both versions must have had the same input.** If an early step is not repeatable, outputs differ
  for reasons that have nothing to do with the change. Record it first, see
  `measurement.replay_stages`.
- `same` must see everything that the scorer sees. Compare the sources as well as the text if both
  are scored.
- Effects that are no part of the output, such as time and cost, need their own measurement.
- `ValueError` for different sets of cases and for scores that are not finite. Errors of the scorer
  are passed on, and there is no partial result.
- Holds no state; safe for threads if the scorer is.

## Tests

`tests/measurement/changed_only` compares with full scoring by an exact scorer on random versions,
counts the calls, and covers noise on unchanged outputs, drift of the scorer, empty input, own
comparisons and wrong cases.
