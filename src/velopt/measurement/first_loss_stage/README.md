# Count the first stage that loses the right item

`measurement.first_loss_stage`

## Problem

A selection runs in stages: find candidates, filter, rerank, keep a few. The right item is not in
the result. The end score says how often that happens, not where to work.

## When to use it

- You have cases whose right items are known.
- The output of every stage of a run can be recorded.

This count says which stage is worth a change; take `measurement.replay_stages` to try variants of
that stage on recorded inputs, and `measurement.underfill_counter` to notice short results in
service, where no right answers are known.

## Approach

Follow each right item through the recorded outputs and stop at the first stage that does not pass
it on. Keep apart an item that never came in, one that was thrown out, and one that was ranked below
the limit: each asks for another cure.

## Baseline implementation

[baseline.py](baseline.py) counts the right items in the last stage's output.

## Optimized implementation

[optimized.py](optimized.py): `first_loss(cases)`. A right item may have several acceptable
representatives. Each stage gives its items best first and, if it passes on only some, its `limit`.
Counts come per group of case, and a list names every lost item with its rank. Stages of different
runs are refused.

## Usage

```python
from velopt.measurement import SelectionCase, SelectionStage, first_loss

case = SelectionCase(
    right=[{"doc-7"}],
    stages=[
        SelectionStage("find", run="r1", items=["doc-1", "doc-7", "doc-3"], limit=3),
        SelectionStage("rerank", run="r1", items=["doc-1", "doc-3", "doc-7"], limit=2),
    ],
)
print(first_loss([case]).losses[0])
```

## Benchmark

```bash
velopt bench measurement.first_loss_stage --quick
```

Simulated selections. Both report the same number found; only the second names stages.

## Time complexity

O(total length of the recorded outputs + right items × stages × representatives).

## Space complexity

O(one case's outputs + the list of losses).

## Trade-offs

- Recording every stage's output costs space and care; for a single stage the end score is enough.
- A loss at one stage hides what later stages would have done with the item: after a fix, count
  again.

## Limitations

- The right answers have to be known and complete; an unlisted good representative counts as lost.
- An item that a later stage adds back is still counted at its first loss, marked `recovered`.
- `ValueError` for differing stage names or runs, a case without right items, an empty set of
  representatives or a negative limit.
- No shared state; safe from any thread.

## Tests

`tests/measurement/first_loss_stage` covers each way of losing an item, limits, representatives,
groups, mixed runs and agreement with the end score on random selections.
