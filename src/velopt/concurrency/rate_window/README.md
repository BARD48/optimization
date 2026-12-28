# Quota per window

`concurrency.rate_window`

## Problem

A provider allows a known number of calls in a minute. Code that sends and waits for the refusal
finds out about the quota again with every call. The refused calls cost a round trip each, often
count against the quota themselves, and those that come back first after the pause win, not those
that waited longest.

## When to use it

- The quota is known: calls in a minute, a second or an hour.
- More calls are made than it allows, at least at times.
- The order of the calls matters, or nobody may wait for ever.

## Approach

Count what you send. Let a call go when the window has room, keep the others in line, and treat a
refusal as news about that one target.

## Baseline implementation

[baseline.py](baseline.py) sends at once, sleeps as long as the refusal says and sends again, each
call for itself.

## Optimized implementation

[optimized.py](optimized.py), for each target:

1. Remembers when the last `quota` calls started. One more may start when the oldest of them is a
   `window` ago. As the window slides, no stretch of that length ever holds more than `quota`.
2. Keeps waiting calls in order of arrival. Only the first sleeps, until the exact moment; the
   next one is woken when it leaves, so nobody polls.
3. On `QuotaRefused(retry_after)` pauses only this target, and puts the call back at its old
   place, before everything that came later.
4. Forgets targets that have been idle for longer than a window.

## Usage

```python
import asyncio

from velopt.concurrency import MinuteQuota, QuotaRefused

quota = MinuteQuota(30, window=60.0)


async def send(text):
    status, retry_after = 200, None  # replace with the real call
    if status == 429:
        raise QuotaRefused(retry_after)
    return text.upper()


async def main():
    texts = ["one", "two", "three"]
    print(await asyncio.gather(*(quota.call("provider", lambda t=t: send(t)) for t in texts)))


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `quota` | calls that may start in any `window` |
| `window` | seconds; default 60 |
| `max_refusals` | how often a refused call is repeated before the refusal is raised; default 5 |
| `clock`, `sleep` | for tests |

## Benchmark

```bash
velopt bench concurrency.rate_window --quick
```

Two simulated providers get more calls than they allow. Both ways bring all answers. Compare
`sent` and `refused`; `simulated_min` cannot get much shorter, because the quota decides it.

## Time complexity

O(log w) comparisons and at most one short list move for each call, with w calls waiting.

## Space complexity

O(quota + waiting calls) for each active target.

## Trade-offs

- It does not make the work faster than the quota allows. It saves refused calls and keeps the
  order.
- Below the quota it adds a little bookkeeping and nothing else.
- At the start of a window all free places are used at once. If the other side dislikes bursts,
  use a smaller `quota` with a shorter `window`: 5 in 10 s instead of 30 in 60 s.

## Limitations

- It counts only its own calls. Several processes that share a quota need a share each, or a
  counter in a common store.
- It counts when calls start here, and the other side when they arrive. A delay on the way can
  move two calls closer together, so leave a small margin in `quota` or `window`.
- A refused call has used a place in the window, because it was sent.
- Errors other than `QuotaRefused` are raised at once and not repeated.
- A cancelled call leaves the line. If it was cancelled while sending, its place stays used.
- `ValueError` for a quota below 1, a window that is not positive or negative `max_refusals`.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/rate_window` checks random loads with refusals and cancellations against the
quota in every window, the order, the place of a refused call, the pause of one target only, and
that idle targets are forgotten.
