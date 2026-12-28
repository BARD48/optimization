# Judge every pair in both orders

`measurement.swapped_judgement`

## Problem

A judge, a person or a model, compares two outputs side by side and favours a position. Judged once,
whichever variant is shown first collects wins it did not earn.

## When to use it

- Two variants are compared by a judge that returns a preference.
- The judge costs little enough to be asked twice.

Take `measurement.mirrored_order` or `measurement.balanced_order` to order timed runs; here it is
the place in front of a judge that has to cancel.

## Approach

Ask about `(a, b)` and about `(b, a)`, with nothing that tells the sides apart. A side wins only if
both answers name it. If they differ, the pair is a tie and is counted as a disagreement. If one
answer fails, the pair is undecided.

## Baseline implementation

[baseline.py](baseline.py) shows `a` first and `b` second, once.

## Optimized implementation

[optimized.py](optimized.py): `judge_pair(a, b, judge)` and `judge_pairs(pairs, judge)` with the
counts. Any callable that answers `"first"`, `"second"` or `"tie"` is a judge.

## Usage

```python
from velopt.measurement import judge_pairs


def likes_the_first(left, right):
    return "second" if len(right) > len(left) + 2 else "first"


tally = judge_pairs([("yes", "yes."), ("no", "not at all")], likes_the_first)
print(tally.wins_a, tally.wins_b, tally.ties, tally.disagreements)
```

## Benchmark

```bash
velopt bench measurement.swapped_judgement --quick
```

A seeded judge that favours the first place, on pairs of known quality. Both ways agree on the
clearly different pairs; `wrong_wins` counts the worse output being declared the winner.

## Time complexity

Two judgements per pair, twice the baseline.

## Space complexity

O(pairs) verdicts.

## Trade-offs

- **It costs twice as many judgements.** For a judge that has no preference for a place, the second
  call adds nothing.
- More ties: small real differences that the bias hid stay unresolved, so more pairs may be needed.
- A judge that answers at random is not repaired; its disagreements merely show it.

## Limitations

- Only the preference for a place cancels. A taste for length or style stays.
- The judge must be given outputs that do not name their side; texts that say "version A" break it.
- Judges run one after another; errors of type `Exception` make the pair undecided.
- No shared state; thread safety is that of the judge.

## Tests

`tests/measurement/swapped_judgement` shows that a biased judge's wrong wins vanish, checks what the
judge receives, ties, disagreements and every kind of failed verdict.
