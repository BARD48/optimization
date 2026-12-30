# Equivalence of a system that does not repeat itself

`measurement.self_disagreement`

## Problem

After a change, a third of the outputs differ from those of the old version. But the system asks a
model, or depends on the order in which things arrive, and two runs of the old version differ too.
"Equal" cannot be demanded, and "different" says nothing.

## When to use it

- The same inputs can be run several times through both versions.
- Outputs can be compared part by part: items retrieved, their order, what was chosen, a number.
- The change is meant to keep the behaviour: a refactoring, a new library, a faster path.

## Approach

Let the system's own disagreement be the measure. Accept the new version if old and new disagree
not more than two runs of the old one, by a margin chosen beforehand. Keep things that must never
happen as exact rules.

## Baseline implementation

[baseline.py](baseline.py) runs each version once and lists the inputs that differ.

## Optimized implementation

[optimized.py](optimized.py), the function `compare_versions`:

1. For each input and observable: the mean disagreement of all pairs of old runs, of all pairs of
   new runs, and of all old-new pairs.
2. `excess` is across minus within the old; `instability` is within the new minus within the old.
3. Draws the inputs again, with replacement, for an interval of each mean.
4. `pass` if both intervals end below the margin, `fail` if one begins above it, else `undecided`.
5. Rules in `never` are checked on every output; one breach by the new version fails.
6. `exclude` names outputs that cannot be compared. Their inputs are left out and counted; too many
   give `undecided`.

## Usage

```python
import random

from velopt.measurement import Observable, compare_versions, same_set


def run(seed):  # in real life: one run of a version over all inputs
    pick = random.Random(seed)
    return {
        number: {"found": [item for item in range(10) if pick.random() < 0.95]}
        for number in range(50)
    }


old, new = [run(1), run(2)], [run(3), run(4)]
report = compare_versions(old, new, [Observable("found", same_set, margin=0.05)])
found = report.observables["found"]
print(report.verdict, f"within {found.within_old:.3f}, across {found.across:.3f}")
```

| Agreement | Empty |
|---|---|
| `same_set` (shared over all) | two empty ones agree, one empty one does not |
| `same_order` (equal places) | as above |
| `same_value` | plain equality |
| `within(tolerance)` | `None` equals only `None` |

## Benchmark

```bash
velopt bench measurement.self_disagreement --quick
```

Harmless and harmful changes to a simulated search. `harmless_refused` and `harmful_accepted` count
wrong judgements. On a system that repeats itself plain equality does as well with half the runs.

## Time complexity

For each input and observable (r² comparisons for r runs of each version), then
O(resamples × inputs).

## Space complexity

O(inputs × resamples) for the drawn indices.

## Trade-offs

- At least four times the work of one run, and more runs when the system varies much: a noisy
  system gives wide intervals and `undecided`.
- The margin is a decision, not a statistic. Set it from what a user would notice.

## Limitations

- **A new version that gives only one of the old version's answers passes.** If the old one was
  wavering between two answers and the new one always gives the same, it is as near to an old run
  as old runs are to each other. `instability` far below zero shows it; whether that is wanted is
  yours to say.
- Means over inputs hide a change that is severe for a few. Look at `worst`, put what matters into
  `never`, or compare that group of inputs on its own (`measurement.at_risk_slice`).
- Run the versions in turns. Old runs made within a minute and new ones a day later differ by the
  day as well.
- The exclusion rule must be fixed before the new outputs are seen. Exclusions caused by the new
  version alone are counted in `excluded_only_new`; look at them.
- Several observables are judged each on its own, without a correction. All must pass.
- With few inputs the interval is too narrow; fewer than `min_inputs` are `undecided`.
- `ValueError` for fewer than two runs, a missing observable, an agreement outside 0 to 1, or
  impossible options. Errors of your functions pass through.

## Tests

`tests/measurement/self_disagreement` checks the means against counting all pairs, exact equality of
deterministic systems, known harmless and harmful changes over many seeds, a less stable new
version, the case that the criterion cannot see, rules, exclusions, empty values and wrong input.
