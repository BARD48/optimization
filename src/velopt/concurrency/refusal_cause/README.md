# The cause of a refusal

`concurrency.refusal_cause`

## Problem

A service refuses a call with "too many requests". That can mean two things: too many calls at the
same time, or too many calls in this minute. A client that lowers its number of parallel calls after
each refusal is right in the first case. In the second it gives capacity away for nothing, and the
next minute finds it with few slots, although the service would take them all.

## When to use it

- A service limits calls for each minute, perhaps also parallel calls, and its refusals do not say
  reliably which limit was hit.
- The client adjusts its own limit on parallel calls, for example with
  `concurrency.adaptive_limit`.

## Approach

Remember how many calls the service has served at the same time. If a call is refused with no more
calls under way than that, their number is not the reason: wait, but keep the slots.

## Baseline implementation

[baseline.py](baseline.py) blames every refusal on the number of parallel calls.

## Optimized implementation

[optimized.py](optimized.py):

1. Each call runs inside `with judge.watch() as call:`. The calls that are under way at one moment
   form a group.
2. When all calls of a group have been answered, its size is proven. One refusal, error or
   cancellation in the group, and it proves nothing; the calls that are left form a new group.
3. `call.refused()` compares the number of calls that were under way when the call was sent with the
   largest proven number, and returns `"rate"` or `"parallel"`.
4. What the service states itself wins: `call.refused(stated="parallel")`. It also deletes proofs
   that say otherwise.
5. A proof counts for `remember` seconds. If the service lowers its limit on parallel calls, the
   client learns it after that time at the latest.

## Usage

```python
from velopt.concurrency import RefusalJudge

judge = RefusalJudge(remember=900)


def send(reply, slot):
    with judge.watch() as call:
        if reply["status"] == 429:
            stated = {"concurrency": "parallel", "requests": "rate"}.get(reply.get("limit"))
            slot["overloaded"] = call.refused(stated=stated) == "parallel"
        else:
            call.answered()


slot = {}
send({"status": 200}, slot)
send({"status": 429}, slot)
print(judge.proven, slot)  # 1 {'overloaded': False}
```

With `AdaptiveLimit`, set `slot.overloaded = True` for `"parallel"` and leave it alone for `"rate"`.
How long to wait after `"rate"` is the business of `concurrency.rate_window` or
`concurrency.learned_quota`.

## Benchmark

```bash
velopt bench concurrency.refusal_cause --quick
```

Simulated jobs go through an adaptive limit to a service with a limit for each window, and to one
with a limit on parallel calls. Compare the time until all jobs are done, the refusals and the mean
number of slots.

## Time complexity

O(1) amortised for each call: every group is added once and removed once.

## Space complexity

O(calls under way). Groups and proofs are kept only if they are larger than their neighbours, so
there are never more of them than parallel calls.

## Trade-offs

- With a service that has only a limit on parallel calls there is nothing to win: the first refusal
  above the proven number is `"parallel"` here too.
- If the service lowers its limit on parallel calls, refusals are misread as `"rate"` until the old
  proof is forgotten. A shorter `remember` learns that sooner and forgets good proofs sooner.
- While only the rate refuses, nothing holds the limit on parallel calls back, so it may grow. Give
  the adaptive limit a ceiling; otherwise the client runs into the end of the window with more calls
  at once.
- If each refusal says what it means, you do not need this.

## Limitations

- The judge sees only the calls of this process. If others share the same account, a small number of
  parallel calls here can be a large one at the service.
- One judge for each service and account. Do not mix calls to different ones.
- The first refusals, before anything is proven, are `"parallel"`: the careful answer.
- A call that ends without a report, by an error or a cancellation, proves nothing. A second report
  raises `RuntimeError`; an unknown `stated` and a `remember` that is not above 0 raise
  `ValueError`.
- Thread-safe, never waits, and independent of an event loop.

## Tests

`tests/concurrency/refusal_cause` compares the proven number with a slow, literal evaluation of its
definition on random histories, and covers stated causes, ageing with a hand-made clock, errors,
cancellation, threads and bounded memory.
