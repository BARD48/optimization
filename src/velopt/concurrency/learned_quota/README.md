# Learned quota

`concurrency.learned_quota`

## Problem

A service refuses calls above some number for each minute, and the number is not known: it is not
documented, depends on the contract, or changes. So somebody guesses. A guess that is too low
leaves part of the quota unused for ever. One that is too high is refused in every single minute,
and nobody learns from it.

## When to use it

- Refusals can be recognised (status 429 or the like), but come without the size of the quota.
- The quota applies to a window of time, and there are many calls over many windows.
- Background and interactive calls share it, and the interactive ones should not find it used up.

## Approach

The calls that were accepted in a window before one was refused are the quota. Remember that
number, keep to it, and try slightly more only now and then.

## Baseline implementation

[baseline.py](baseline.py) keeps to a constant and closes until the next window when it is refused.

## Optimized implementation

[optimized.py](optimized.py):

1. `ask` counts the calls of the present window for each target and says 0 (go) or how long to
   wait.
2. `refused` takes the call out of the count. What is left was accepted, and becomes the estimate.
   When many calls run side by side, each further refusal corrects it.
3. A refusal close to the beginning or the end of a window teaches nothing. The clock of the
   service may differ a little, so the call may belong to the neighbouring window.
4. One window can lower the estimate to half at most: a single odd refusal does not destroy what
   was learned.
5. Before the first refusal the estimate doubles after each window that was too small. Afterwards
   it grows by a twentieth, and only after `patience` windows that were used up without a refusal.
6. Background callers are let go only while more than `reserve` is left.

## Usage

```python
import asyncio

from velopt.concurrency import LearnedQuota

quota = LearnedQuota(start=20, highest=5000, window=60.0, reserve=0.2)


async def send(number):
    return 200  # or 429


async def call(number, background=False):
    while True:
        while wait := quota.ask("service-a", background=background):
            await asyncio.sleep(wait)
        status = await send(number)
        if status != 429:
            return status
        quota.refused("service-a")  # retry_after=... if the answer says it


async def main():
    print(await asyncio.gather(*(call(number) for number in range(5))))
    print("believed quota:", quota.estimate("service-a"))


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `start` | the first estimate |
| `lowest`, `highest` | the estimate never leaves this range |
| `window` | seconds of the quota's window |
| `reserve` | share of the estimate that background callers leave free |
| `edge` | share of the window at both ends in which refusals teach nothing |
| `patience` | full windows without a refusal before a little more is tried |

## Benchmark

```bash
velopt bench concurrency.learned_quota --quick
```

Two simulated services with different quotas, and one guess for both that is too low for the first
and too high for the second. All answers are the same. Compare `refused` and `simulated_min`; with
little work, learning has cost some refusals and has not paid them back yet.

## Time complexity

O(1) for each call.

## Space complexity

O(targets), at most `max_targets`. No list of calls is kept.

## Trade-offs

- Learning costs refusals: some to find the quota, and one now and then when more is tried. If the
  quota is documented, use it, for example with `concurrency.rate_window`.
- Where refusals are punished, by a longer block for example, a low constant is safer.
- After the quota was raised, the estimate follows slowly.

## Limitations

- The windows here begin at full multiples of `window` on the clock, as most services count them. If
  the service counts from the first call, or slides its window, the estimate may settle somewhat
  lower than its quota.
- If other programs use the same quota, the estimate is what they leave over.
- `edge` should be longer than a call takes. A refusal that arrives in the middle of the next
  window is counted there.
- Once a refusal has shown the quota, only windows that were used up completely can raise the
  estimate. Background callers alone leave the reserve free, so they never raise it.
- The estimates are not stored; a new process starts at `start`.
- It answers how long to wait and does not wait itself. After waiting, ask again.
- `ValueError` for ranges and shares that make no sense.
- Thread-safe, and usable from an event loop.

## Tests

`tests/concurrency/learned_quota` drives simulated services with a hand-made clock and checks that
the estimate finds the quota and follows it up and down, the edges, both bounds, the reserve,
separate targets, a clock that is set back, and many threads.
