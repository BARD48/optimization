# Effort by need

`concurrency.effort_router`

## Problem

Every request goes the same expensive way: a full search, a large model, a plan with several steps.
Many of them would be answered just as well by a lookup, and some need no work at all.

## When to use it

- Requests differ widely in what they need, and a cheap look at the request tells most of them
  apart.
- There is a light way that gives the same answer for the easy ones.
- Too much effort only costs time; too little costs quality.

## Approach

Decide first, with a small and quick decision that also says how sure it is. Take the lighter way
only if it is sure enough. Everything else, including a decision that is late or fails, goes the
thorough way, as it would have without a decision.

## Baseline implementation

[baseline.py](baseline.py) sends every request the thorough way.

## Optimized implementation

[optimized.py](optimized.py):

1. `choose_effort` asks `decide(request)` for an `Effort` (`NONE`, `LIGHT` or `DEEP`) and a
   confidence. The decision has a time limit of its own.
2. The answer is taken only from the confidence `sure` on. Doubt, delay, errors and nonsense mean
   `DEEP`.
3. `shares` counts how many went which way and why, so you can see whether the decision earns its
   cost.
4. `calibrate_routes` takes examples with their known need and a `bound`: the share that may get
   too little effort. It returns the lowest `sure` that keeps the bound on them. If none does, the
   result is infinite, and everything goes the thorough way.

## Usage

```python
import asyncio
from collections import Counter

from velopt.concurrency import Effort, calibrate_routes, choose_effort


async def decide(question):
    if question == "thanks":
        return Effort.NONE, 1.0
    return (Effort.DEEP, 0.9) if "why" in question else (Effort.LIGHT, 1 / len(question.split()))


examples = [("thanks", Effort.NONE), ("price", Effort.LIGHT), ("best day to visit", Effort.DEEP)]


async def main():
    found = await calibrate_routes(examples, decide, bound=0.01)
    shares = Counter()
    for question in ("thanks", "address", "why so late", "which one of these"):
        print(
            question, (await choose_effort(question, decide, sure=found.sure, shares=shares)).name
        )
    print(found, dict(shares))


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.effort_router --quick
```

Questions about how often a word occurs. An index is right for plain words, a scan of all words is
right for patterns too. The answers of both variants must be equal, and the shares of the ways are
shown.

## Time complexity

The decision plus the chosen way. `calibrate_routes` makes one decision for each example and sorts
them.

## Space complexity

O(1) for a choice, O(examples) for the calibration.

## Trade-offs

- Every request pays for the decision. If most of them need the thorough way, that is lost time:
  look at the shares.
- The examples decide how good the bound is. A few dozen say little about rare cases, and the bound
  is kept on the examples, not promised for tomorrow's requests. Repeat the calibration when the
  requests change.
- If the light result can be checked after the fact, `concurrency.race_cheap_path` or
  `concurrency.judge_cascade` need no prediction.
- A separate routing call can be saved where the first model call must choose a tool anyway: make
  "answer now" one of the tools and let it carry the answer. An easy request is then done after
  that one call. `choose_effort` is not needed for this.

## Limitations

- `decide` is a coroutine function and has to respect cancellation; one that blocks the event loop
  cannot be stopped by the limit.
- Errors of `decide` are never raised. They only show up as `failed` in `shares`.
- `NONE`, `LIGHT` and `DEEP` form an order: a higher effort must be able to replace a lower one.
- `ValueError` for a limit that is not above 0, a bound outside of 0 to 1 and a calibration without
  examples.
- No state. A `Counter` that is shared between threads needs a lock around the call.

## Tests

`tests/concurrency/effort_router` covers sure, unsure, broken and late decisions, a cancelled
caller, and compares the calibration with trying every threshold on random examples.
