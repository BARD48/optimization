# Cap on the reuse streak

`caching.reuse_streak_cap`

## Problem

A result is made from the previous result (an updated summary, a patched index, a re-encoded
image) and a check says it is good enough. Each step loses a little. The check compares one step,
so it passes every time, and after many steps the result is far from its source.

## When to use it

- Deriving is much cheaper than computing from the source, and can lose or distort something.
- The check cannot, or cannot cheaply, compare with the source.

`rolling_prefix` reuses parts whose combination is exact, `trusted_change_list` decides whether to
believe what a source says about changes; this limits how far a derived result may drift.

## Approach

Count the reuses since the last full run. At the limit, or when that run is too old, compute from
the source and make it the new base.

## Baseline implementation

[baseline.py](baseline.py) derives as long as the check passes.

## Optimized implementation

[optimized.py](optimized.py): `ReuseChain.get(key, source)` returns the value, the reason (`first`,
`check failed`, `streak`, `age` or `reused`) and the number of reuses. Only a full run resets the
count.

## Usage

```python
from velopt.caching import ReuseChain

chain = ReuseChain(sum, lambda total, numbers: total + numbers[-1], max_reuses=2)
reasons = [chain.get("k", list(range(n))).reason for n in range(1, 6)]
assert reasons == ["first", "reused", "reused", "streak", "reused"]
```

## Benchmark

```bash
velopt bench caching.reuse_streak_cap --quick
```

A growing list of facts whose update from the previous version drops one now and then. The facts
missing on average and the full runs are reported.

## Time complexity

One derivation or one full run per call.

## Space complexity

One result for each of at most `max_chains` chains.

## Trade-offs

- A full run is paid at regular intervals, also when nothing was lost.
- A smaller limit means less drift and more cost; there is no value right for all.
- An exact derivation needs no cap.

## Limitations

- The loss within one streak is not detected, only bounded.
- `None` from `derive` means "not usable", so a result cannot be `None`.
- Raises `ValueError` for wrong limits; errors of the functions are raised.
- Thread-safe; calls for one chain wait for each other.

## Tests

`tests/caching/reuse_streak_cap` covers each reason, the reset, failures, separate and forgotten
chains, drift against always reusing, and concurrent callers.
