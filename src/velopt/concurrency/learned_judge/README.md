# A cheap judge trained on the expensive one

`concurrency.learned_judge`

## Problem

A costly judge, a person or a large model, decides every case. No cheap judge exists, and the past
verdicts lie unused in a log.

## When to use it

- The answer is yes or no, and it shows in the words of the case.
- There are some hundreds or thousands of past verdicts for each group of cases.
- A known, small error rate is acceptable.

Related: `concurrency.judge_cascade` assumes that a cheap judge exists already; this one makes it.
`indexing.calibrated_gate` puts a threshold on a score that is there, `indexing.sparse_model`
applies a model trained elsewhere, and `measurement.split_by_root` keeps copies on one side of a
split.

## Approach

Train a very small classifier on the log. Choose its borders for "sure yes" and "sure no" on
verdicts it did not see, so that the error rate holds with a one-sided confidence bound. Let it run
in shadow first. Then let it decide the confident cases, keep checking a share of them, and stop it
when they disagree more than the allowed rate explains.

## Baseline implementation

[baseline.py](baseline.py) asks the expensive judge every time.

## Optimized implementation

[optimized.py](optimized.py), `LearnedJudge`:

1. Features are hashed words and the group; the model is logistic regression in plain Python.
2. Keys, not rows, are split into a part to fit on and a held-out part. Copies and near-copies
   share a key. The held-out part counts each key once.
3. A border is widened from the surest case outwards while the exact binomial bound holds, and the
   first failure ends it. The order comes from the scores alone, so trying many borders does not
   weaken the confidence.
4. A class is decided only if it passed on its own and errs at most half as often as "always the
   other answer" would be wrong. A group is decided only if enough of its keys were trained on.
5. In shadow, every case goes to the expensive judge and `counts.shadow_*` record agreement.
6. Live, a share of all cases goes to the expensive judge anyway. Only these random ones, and those
   from before, choose borders later: the hard cases alone would give a wrong picture.
7. Too many disagreements stop a class or a group. Training again returns to shadow.
8. `new_rules` forgets everything; a verdict of the old rules that arrives late is not logged.

## Usage

```python
import asyncio

from velopt.concurrency import Case, LearnedJudge


async def reviewer(case):
    return "refund" in case.text


async def main():
    judge = LearnedJudge(reviewer, version="2030-01", min_group=10)
    for number in range(2000):
        word = "refund" if number % 3 == 0 else "hello"
        case = Case(f"{word} order {number}", "shop", key=str(number))
        judge.add(case, word == "refund", version="2030-01")
    print(judge.train())
    print(await judge.judge(Case("refund please", "shop")))  # in shadow: the reviewer decides
    judge.go_live()
    print(await judge.judge(Case("refund please", "shop")))


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `max_error`, `confidence` | the error rate to keep, and how sure to be of it |
| `held_out` | share of keys that choose the borders |
| `min_group` | keys a group needs in the training part |
| `min_decided` | held-out cases before the first test of a border |
| `check_share` | share of cases that goes to the expensive judge in any case |
| `window` | checked decisions that the stop rule looks at |

## Benchmark

```bash
velopt bench concurrency.learned_judge --quick
```

Synthetic messages with a hidden rule and noise. Compare `expensive_calls`, `saved_share` and
`errors`. The data set `small` has too few verdicts to prove anything, and `no_rule` has verdicts
that follow nothing: both save nothing.

## Time complexity

Training: O(epochs * n * f) for n verdicts of f words, plus the choice of borders, which is O(n^2)
at worst. A judgement is O(f). Training computes without awaiting; with a large log, call it where
that does no harm.

## Space complexity

O(`max_log` * f) for the log and O(number of distinct words, at most `dimensions`) for the model.

## Trade-offs

- **The verdicts are not those of the expensive judge.** The rate is bounded among the cases that
  are decided, over traffic like the held-out one.
- A high `confidence` or a low `max_error` needs many verdicts before anything passes.
- A larger `check_share` notices a change sooner and saves less.

## Limitations

- The bound is for the whole of the held-out cases, not for each group. A group can be worse; only
  the checks on it show that.
- It does not bound how many cases of a rare class are missed. A class that the classifier says
  "no" to can still hold some of the "yes" cases.
- The bound counts different keys once. Traffic that repeats one case very often weighs it more.
- Keys that are too fine let copies into both parts and make the bound look better than it is.
  A key per document or session is often right.
- The stop rule looks again after every check, so over a long time it can stop a good judge. That
  costs calls, not errors. With a small `check_share` it is slow to notice a bad one.
- A change of the input that the checks have not yet seen is decided by the old model. Call
  `new_rules` whenever you know the rules changed.
- Only words are seen: a rule about numbers, order or meaning is not learned, and nothing passes.
- The log is in memory. Feed it again after a restart with `add`, and pass `uniform=False` for
  verdicts that were not a random sample.
- For one event loop.

## Tests

`tests/concurrency/learned_judge` covers the bound, shadow mode, unknown groups, classes that do
not pass, imbalanced and random verdicts, copies, the checks and the stop, new rules during a
call, errors of the expensive judge, the bounded log and repeatability.
