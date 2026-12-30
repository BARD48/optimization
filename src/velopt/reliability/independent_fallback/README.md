# Fall back to something independent

`reliability.independent_fallback`

## Problem

The fall-back shares the exhausted allowance, account or closed gate of the target that failed.
Switching to it only adds waiting and more refused requests.

## When to use it

- Several targets (models, providers, regions, keys) of which some share a limit or a gate.
- The refusal says what ran out.

For a preferred way with few places and an alternative use `concurrency.overflow_route`; for
streams `reliability.first_byte_fallback`; `reliability.retry_policy` decides how to repeat one
call. This technique decides which targets are still worth a call.

## Approach

Declare per target what it shares. When an error names a used-up resource, skip every target that
needs it. Retry the first target less when an independent one is there. When nothing independent is
left, fail at once and say why.

## Baseline implementation

[baseline.py](baseline.py) tries the next in the list, each with the same number of attempts.

## Optimized implementation

[optimized.py](optimized.py): `choose_fallbacks` filters candidates and keeps their order;
`call_with_fallbacks` adds the attempts and the pauses.

## Usage

```python
from velopt.reliability import Target, choose_fallbacks

shared = Target("a-large", frozenset({"account:a"}))
others = [Target("a-small", frozenset({"account:a"})), Target("b", frozenset({"account:b"}))]
choice = choose_fallbacks(shared, others, used_up={"account:a"})
print([t.name for t in choice.targets], dict(choice.skipped))
```

Run the example with `velopt demo reliability.independent_fallback`.

## Benchmark

```bash
velopt bench reliability.independent_fallback --quick
```

One account is used up; three targets depend on it, a fourth does not. Both variants get the same
answers. Look at `sends` and `seconds_paused`.

## Time complexity

O(targets x resources) per failure.

## Space complexity

O(targets).

## Trade-offs

- It is only as good as the declarations. A resource you forget to declare is not skipped; one you
  declare too widely hides a target that would have worked.
- With unrelated targets it behaves like the plain list, with fewer retries on the first.

## Limitations

- It remembers nothing between calls; combine with `reliability.cooldown` for that.
- `sleep` blocks; there is no asyncio version, but `choose_fallbacks` is a pure function.
- `ValueError` for no targets or bad numbers; `NoIndependentTarget` when nothing is left. Other
  errors than `unavailable` pass through. Thread-safe.

## Tests

`tests/reliability/independent_fallback` covers skipping, unknown resources, attempt counts, the
order, the final error and agreement with the plain list.
