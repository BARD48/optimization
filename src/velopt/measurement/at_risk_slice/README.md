# A gate of its own for the cases at risk

`measurement.at_risk_slice`

## Problem

One of two retrievers is dropped, or the pool of candidates is halved. The mean score over the test
set hardly moves, and the change goes in. A few percent of the cases, those that only the dropped
part could serve, are now all lost.

## When to use it

- A change cuts capacity: a component, a pool, a limit, a number of items kept.
- The reference run can record which component alone found each right answer, or how deep in the
  pool it stood.

## Approach

From the reference run alone, choose the cases that the change is most likely to lose. Demand of
this slice what is demanded of the whole set: not worse by more than a margin. Fix slices and rule
before the candidate is run.

## Baseline implementation

[baseline.py](baseline.py) compares the two means over all cases.

## Optimized implementation

[optimized.py](optimized.py):

1. `plan_gate` takes the reference records and the rules of the slices. It returns a plan with the
   members, the margin and a digest of all of it. No candidate is known at this point.
2. `judge` pairs the candidate's scores with the baseline's, case by case.
3. Each group passes if a one-sided test rejects a loss of the margin or more, fails if the whole
   upper bound lies below it, and is `undecided` otherwise. One made-up gain and one made-up loss
   are added, so that a few unchanged cases are not taken for proof.
4. A slice that is small, unlabelled or lacks scores is `undecided`.
5. Several slices are corrected by Holm's method or by division.

## Usage

```python
from velopt.measurement import ReferenceCase, only_found_by, plan_gate

reference = {
    number: ReferenceCase(1.0, frozenset({"words"} if number % 20 == 0 else {"meaning"}))
    for number in range(1000)
}
plan = plan_gate(reference, {"only words": only_found_by("words")}, margin=0.07)
print("store before the candidate runs:", plan.digest[:12])

candidate = {number: 0.0 if number % 20 == 0 else 1.0 for number in reference}
decision = plan.judge(candidate)
print(decision.whole.verdict, decision.slices["only words"].verdict, decision.verdict)
```

## Benchmark

```bash
velopt bench measurement.at_risk_slice --quick
```

Simulated searches from which a retriever is removed. `losses_passed` counts harmful changes that
got through. For harmless changes both gates say the same.

## Time complexity

O(cases × slices).

## Space complexity

O(cases × slices) for the members.

## Trade-offs

- The reference run has to record who found what.
- A slice is small. To show that nothing was lost in it takes many cases of that kind: with a small margin
  and no change at all, still several dozen. Otherwise the answer is `undecided`.
- For a pass of the whole gate no correction would be needed, because every group has to pass. The
  correction makes it stricter; it protects a statement about single slices. Use `none` if only the
  overall verdict counts.

## Limitations

- **Choosing cases for having succeeded biases them downwards.** If the reference does not repeat
  itself, the same system run again does worse on them. Give `baseline_scores` from a second
  reference run.
- Only foreseen kinds of loss get a slice. A change can harm cases that no rule selects.
- The test uses a normal approximation on paired differences; with very few cases it is rough.
  Cases are assumed to be independent.
- A slice says nothing about cases that the reference missed and the candidate might gain.
- The digest shows afterwards whether the plan was changed; nothing forces you to store it.
- `ValueError` for impossible options and scores outside 0 to 1. Plans are immutable values.

## Tests

`tests/measurement/at_risk_slice` shows a passing average with a failing slice, membership from the
reference alone, empty, small and unlabelled slices, missing scores, the share of false passes at
the margin, both corrections, and the bias of a single noisy reference run.
