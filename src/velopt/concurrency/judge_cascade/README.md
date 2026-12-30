# Judge cascade

`concurrency.judge_cascade`

## Problem

A good judge is slow or costs money: a large model, a person, an exact comparison. It is asked
about everything, although most cases are clear, and many are the same as one it has seen before.

## When to use it

- The question has a yes-or-no answer: spam or not, relevant or not, equal or not.
- Something cheaper is right in the clear cases and can tell how sure it is.
- A small number of deviations from the expensive judge is acceptable, or the cheap judge makes no
  mistakes when it is sure.

If no cheap judge exists, only a log of the expensive one's verdicts,
`concurrency.learned_judge` trains one.

## Approach

Put the stages in order of their cost, and let each one say "I do not know". Only what all of them
have passed on reaches the expensive judge.

## Baseline implementation

[baseline.py](baseline.py) asks the expensive judge every time.

## Optimized implementation

[optimized.py](optimized.py):

1. A rule, a plain function, decides the cases that need no judgement, or returns `None`.
2. A verdict given before for the same key is used again. The number kept is bounded, and the
   least recently used one goes first.
3. The cheap judge returns a probability. Outside of the band it decides; inside it abstains.
4. The expensive judge decides the rest.
5. `counts` says how many verdicts each stage gave.

## Usage

```python
import asyncio

from velopt.concurrency import Cascade


async def large_model(text):
    return "refund" in text


async def small_model(text):
    return {"refund please": 0.95, "good morning": 0.02}.get(text, 0.5)


async def main():
    is_complaint = Cascade(large_model, cheap=small_model, band=(0.1, 0.9))
    for text in ("refund please", "good morning", "about my refund", "about my refund"):
        print(text, await is_complaint.judge(text))
    print(is_complaint.counts)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `expensive` | async function that returns the verdict |
| `cheap` | async function that returns the probability of "yes" |
| `band` | from where to where the cheap judge abstains; default 0.1 to 0.9 |
| `rule` | plain function that returns `True`, `False` or `None` |
| `key` | what verdicts are remembered under; default: the item |
| `remember` | how many verdicts to keep; 0 for none; default 10,000 |

**Choosing the band.** Let both judges decide a sample, look at the cases in which they differ, and
make the band wide enough to hold them. Repeat that from time to time: the data changes, and the
cheap judge with it.

## Benchmark

```bash
velopt bench concurrency.judge_cascade --quick
```

Messages with an obvious, a repeated and a hard part, in simulated time. `agreement` is the share
of verdicts equal to those of the expensive judge, and the comparison fails if it is too low.
Compare `expensive_calls` and `simulated_s`.

## Time complexity

For each item the cost of the stages it passes. In the worst case, a cheap judge that always
abstains, that is one cheap call more than before.

## Space complexity

O(`remember`).

## Trade-offs

- **The verdicts are not exactly those of the expensive judge.** The band decides how close they
  are: a wider one means fewer deviations and more expensive calls.
- If the cheap judge abstains most of the time, it only adds its own cost.
- Items that never repeat gain nothing from the memory. Set `remember=0`.

## Limitations

- A probability that is not honest makes the band meaningless. Check it on your own data.
- Verdicts are kept until they are pushed out. If the expensive judge changes its mind, or is
  replaced, make a new `Cascade` or put a version into the key.
- A wrong verdict of the cheap judge is remembered like any other.
- Two calls with the same item at the same time may both ask. Combine it with
  `concurrency.follower_recompute` if that matters.
- An error of the cheap judge is logged and counts as abstaining. One of the expensive judge is
  raised; nothing is remembered. An error of `rule` or `key` is raised.
- `ValueError` for a band outside of 0 to 1 or in the wrong order, or a negative `remember`.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/judge_cascade` checks that the cheap judge never decides inside its band or on
its edges, the order of the stages, the counts, the bounded memory, errors of each stage, and
agreement on random items when the cheap judge is right outside of its band.
