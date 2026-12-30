# Warm up before reporting ready

`reliability.warmup_before_ready`

## Problem

The first real caller of a fresh process pays for lazy imports, connections, compiled patterns,
caches and models. With rolling deployments and autoscaling that caller is not rare.

## When to use it

- Initialisation happens at first use and takes clearly longer than a request.
- Something routes traffic by a readiness answer.

To check that dependencies work, use `reliability.readiness_evidence`; to avoid compiling Python
at start, `reliability.precompiled_start`. This technique runs your own operation once.

## Approach

Run one representative operation on a dummy input, with a time limit, and report ready only after
it succeeded. A failure leaves the process not ready, with the reason, and it is tried again.

## Baseline implementation

[baseline.py](baseline.py), `ReadyAtOnce`, says ready immediately.

## Optimized implementation

[optimized.py](optimized.py), `Warmup`: the operation runs in a thread of its own, once per
process however many threads ask. `state()` is for the probe and never blocks; `wait()` is for a
start-up hook. `seconds` holds the duration of the warm-up, apart from request figures.

## Usage

```python
import re

from velopt.reliability import Warmup

patterns = {}


def handle(text):
    if not patterns:
        patterns["word"] = re.compile(r"\w+")
    return len(patterns["word"].findall(text))


warmup = Warmup(lambda: handle("a dummy input"), timeout=10)
state = warmup.wait()
print(state.ready, state.attempts)
```

Run the example with `velopt demo reliability.warmup_before_ready`.

## Benchmark

```bash
velopt bench reliability.warmup_before_ready --quick
```

A lazily built table of different sizes; both variants give the same answers. Look at where the
entries are built: in the first request or before ready.

## Time complexity

The operation's own, once; O(1) for every later `state()`.

## Space complexity

O(1) besides what the operation keeps.

## Trade-offs

- It does not reduce the work; the process takes longer to become ready, and start-up is longer.
- A dummy input warms only the paths it takes.

## Limitations

- That the operation has no side effects is your promise; nothing enforces it.
- A Python thread cannot be stopped: a hung warm-up stays, and no second attempt starts beside it.
- `ValueError` for a non-positive timeout. Exceptions of the operation become `reason`.
- Thread-safe. From asyncio, call `wait` through `asyncio.to_thread`.

## Tests

`tests/reliability/warmup_before_ready` uses events and an injected clock: once with many callers,
failure and retry, the time limit, a late success and the state while running.
