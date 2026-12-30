# The delegated result is the answer

`concurrency.final_delegation`

## Problem

A coordinator hands a request to a specialised step, which produces the finished output. The
coordinator reads it and produces it again. That is a second costly generation, and the caller sees
nothing until it begins.

## When to use it

- A step often returns something that is already the whole answer.
- Its output can be streamed.
- The coordinator can say, when it delegates, whether that will be so.

Related: `indexing.merge_then_final` runs a costly last stage once for several parts,
`serialization.pass_through` forwards bytes that did not change, and `concurrency.effort_router`
chooses how much work a request gets before the work starts.

## Approach

The delegation carries a declaration: this step alone answers the whole request. If it is set, and
it is the only delegation of the round, the output goes straight to the caller and the loop ends.
Otherwise the output returns to the coordinator as an intermediate result.

## Baseline implementation

[baseline.py](baseline.py) is the same loop with the declaration taken away: every output returns
to the coordinator.

## Optimized implementation

[optimized.py](optimized.py), `coordinate`:

1. A single delegation with `answers_alone` is streamed through `check`, the same stage that the
   coordinator's own output goes through.
2. Until the first piece is sent, a failure, `NothingFound` or an empty output is noted in the
   history, and the coordinator gets another round.
3. After the first piece, an error raises `AnswerBroken`. No second answer is appended.
4. Several delegations run at the same time and are never streamed.
5. The history records the answer exactly as it was sent, with `complete=False` if it broke off.

## Usage

```python
import asyncio

from velopt.concurrency import Delegation, Entry, coordinate


async def translator(text):
    for word in ("guten ", "Morgen"):
        yield word


async def decide(history):
    return [Delegation("translate", history[-1].text, answers_alone=True)]


async def main():
    history = [Entry("user", "good morning, in German")]
    async for piece in coordinate(decide, {"translate": translator}, history):
        print(piece, end="")
    print()
    print(history[-1])


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.final_delegation --quick
```

Simulated requests. Compare `units_produced` and `mean_first_item_s`. The data set `all_combined`
needs two steps for every request and shows that nothing is gained there.

## Time complexity

O(pieces of the output). The baseline produces the output twice.

## Space complexity

O(length of the answer), kept for the history.

## Trade-offs

- **The coordinator no longer reads what is sent.** It cannot correct it, shorten it or adapt its
  tone. Set the declaration only where the step's text is good enough as it is.
- A step that fails in the middle leaves a broken answer. Written by the coordinator, the failure
  would have been hidden behind the wait.

## Limitations

- Everything that must apply to an answer has to be in `check`. A step that does something to the
  coordinator's text outside of `check` (a footer added by the model prompt, for example) does not
  apply to a passed-on text.
- A `check` that holds back the whole text before it releases anything removes the gain in time, not
  the gain in production.
- The declaration is made before the output exists. A step that returns half of an answer without
  an error is passed on as it is.
- With `NothingFound` or an error before the first piece, the next round costs a decision again.
- `decide` must return an async iterable or a sequence of `Delegation`.

## Tests

`tests/concurrency/final_delegation` compares the answers with the baseline, counts the units
produced, and covers the check on both paths, failures before and after the first piece, empty
outputs, parallel delegations, consumers that leave, cancellation, closing of streams and the
history.
