# Layered limits

`concurrency.layered_limits`

## Problem

A service has several rate limits: for each user, for each customer, for everybody together. One
user floods it. Each of those calls is refused by the user's own limit, but only after it has
taken a piece of the common one. Soon the common limit is used up by calls that were never
answered, and all other users are refused too.

## When to use it

- Two or more rate limits apply to the same call, and some of them are shared by many callers.
- The callers cannot be trusted to slow down when they are refused.

## Approach

Ask the narrowest limit first. A wider one is charged only for calls that passed all narrower
ones. If a wide limit refuses, give back what the narrower ones were charged: the caller got
nothing, so it should pay nothing.

## Baseline implementation

[baseline.py](baseline.py) is what a stack of middleware does: independent limiters, the one for
everybody in front. Each charges what reaches it.

## Optimized implementation

[optimized.py](optimized.py):

1. A layer is a token bucket for each key: `burst` calls at once, `rate` a second afterwards. It is
   filled up when it is looked at; there is no timer.
2. `charge` goes from the first layer to the last. At the first refusal it gives back what it
   took, and answers with the name of the refusing layer and the seconds until that one has room.
3. All of this happens under one lock, so no other call sees a chain that is charged halfway.
4. The number of buckets is limited for each layer, because the keys often come from outside.

## Usage

```python
from velopt.concurrency import LimitChain, LimitLayer

limits = LimitChain(
    [
        LimitLayer("user", rate=5, burst=10),
        LimitLayer("customer", rate=50, burst=100),
        LimitLayer("all", rate=500, burst=1000),
    ]
)
decision = limits.charge({"user": "u-17", "customer": "c-3"})
if decision.allowed:
    print("go on")
else:
    print(f"429, Retry-After: {decision.retry_after:.1f}, because of {decision.refused_by}")
```

A layer that gets no key, here `all`, has one bucket for everybody. `cost` charges a call as
several.

## Benchmark

```bash
velopt bench concurrency.layered_limits --quick
```

The same calls are decided first without and then with a flood by one user. Without it, both give
the same decisions. `ordinary_allowed` is the share of the other users' calls that passed during the
flood.

## Time complexity

O(layers) for each call.

## Space complexity

O(keys seen), at most `max_keys` for each layer.

## Trade-offs

- With a single limit, or if callers are slowed down before they reach you, there is nothing to
  gain.
- The narrow limits have the most keys. Asking them first means that every call of a flood looks
  one up; the wide limit alone would be a single counter.
- Many different keys together can still use up the wide limit, as they should. This technique
  protects against few loud callers, not against many.

## Limitations

- One process. Several processes need limits in a common store, and there the same order.
- When more than `max_keys` keys are active at the same time, the ones forgotten start again with a
  full bucket. The wider layers still hold.
- `retry_after` speaks for the refusing layer only. A wider one may refuse the next attempt.
- It does not wait. Use `concurrency.rate_window` to stand in line for a quota.
- `ValueError` for a layer without a positive `rate` and `burst`, repeated names, a key for an
  unknown layer, and a `cost` that no bucket can ever hold.
- Thread-safe, and usable from an event loop.

## Tests

`tests/concurrency/layered_limits` compares random traffic with a slow model of the rules, and
checks that refused calls charge nothing, the wait hint, the bound on keys, a clock that goes back,
and many threads at once.
