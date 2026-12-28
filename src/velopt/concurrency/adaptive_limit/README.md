# Adaptive concurrency limit

`concurrency.adaptive_limit`

## Problem

A limit on parallel calls is chosen once, for the load of that day. When the other side gets
slower, the same number floods it with calls that it refuses. When it gets faster, most of it
stays idle.

## When to use it

- What the other side can take changes: other clients share it, it scales, it has bad hours.
- Overload can be recognised: a refusal, a timeout, an answer slower than some bound.
- Many calls are made, so that a few refusals now and then are an acceptable way to find out.

## Approach

Try a little more as long as it goes well, and clearly less when it does not. This is the rule by
which TCP connections share a line: additive increase, multiplicative decrease.

## Baseline implementation

[baseline.py](baseline.py) is a semaphore with a constant limit.

## Optimized implementation

[optimized.py](optimized.py) has two parts:

1. `LimitControl`, the rule, is a plain state machine that is given the time as an argument.
   - A good call adds `increase / limit`, so about `increase` for one round of calls, and only if
     the limit was reached. Otherwise the limit would grow on a quiet day and be wrong on a busy
     one.
   - An overload multiplies the limit by `decrease`, at most once in `window` seconds: calls sent
     together fail together, and that is one message, not twenty.
   - The limit stays between `floor` and `ceiling`. A call without a signal changes nothing.
2. `AdaptiveLimit`, the gate, lets waiting calls in by order of arrival.

## Usage

```python
import asyncio

from velopt.concurrency import AdaptiveLimit, LimitControl


async def call_service(number):
    await asyncio.sleep(0.001)
    return 200 if number % 7 else 429


async def main():
    gate = AdaptiveLimit(LimitControl(10, floor=2, ceiling=100, window=1.0))

    async def one(number):
        async with gate.slot() as slot:
            status = await call_service(number)
            slot.overloaded = status == 429  # you decide what overload is
            return status

    await asyncio.gather(*(one(number) for number in range(50)))
    print("limit now:", gate.limit)


asyncio.run(main())
```

| Argument of `LimitControl` | Meaning |
|---|---|
| `start` | the first limit |
| `floor`, `ceiling` | the limit never leaves this range |
| `increase` | added for each round of good calls; default 1 |
| `decrease` | factor after an overload; default 0.5 |
| `window` | seconds in which only one decrease happens; about one round trip or more |

## Benchmark

```bash
velopt bench concurrency.adaptive_limit --quick
```

A simulated service takes few calls at a time, then many, then few again. All variants bring back
the same answers. Compare `refused` and `simulated_s` with a limit that is too high for the bad
times and with one that is too low for the good ones.

## Time complexity

O(1) for each call.

## Space complexity

O(waiting calls).

## Trade-offs

- Finding the limit means touching it: there will always be some refused calls. If you know the
  right number and it does not change, a semaphore is simpler and better.
- After a sharp rise of capacity the limit climbs slowly, by `increase` a round.
- With short runs of a few calls it has no time to learn anything.
- A quota for each minute is not a concurrency limit. See `concurrency.rate_window` for that.

## Limitations

- The signal decides everything. If errors with another cause are reported as overload, the limit
  falls for no reason.
- After a decrease the running calls are not stopped; their number falls as they end.
- An exception or a cancellation inside the block leaves the signal at what you set before.
- A cancelled waiter leaves the line and takes no place with it.
- `ValueError` for a range or factor that makes no sense.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/adaptive_limit` checks each rule of the state machine with a hand-made clock,
random signals against the bounds, the gate's limit and order under load, and cancellation while
waiting.
