# Fault injection with proof

`measurement.fault_injection`

## Problem

A test makes the third query fail and checks that the service survives. Later a cache is added, only
two queries are left, and the test still passes: nothing failed any more. A fault that never reached
its target looks exactly like a fault that was handled well.

## When to use it

- You test retries, timeouts, fallbacks and clean-up under errors, delays, hangs and damaged data.
- A resilience test has to stay honest while the code around it changes.
- You want the same faults again when a test failed: they follow from a seed.

## Approach

Name the points where things can break, plan faults for them, and write down every effect. If a
planned fault had none, the run is invalid, even though nothing went wrong in it.

## Baseline implementation

[baseline.py](baseline.py) wraps a function so that one call raises.

## Optimized implementation

[optimized.py](optimized.py):

1. A `Fault` names its point, its kind, and the calls it hits: by number, or as a share that is
   drawn from the seed and the number of the call. The order of threads does not matter.
2. `patch` replaces an attribute of a module, class or instance; `wrap` returns a changed function.
   Both take plain and `async` functions.
3. Every effect is recorded at the moment it happens. Cutting an empty answer or changing a value
   into itself is no effect.
4. Leaving the block undoes the patches in reverse order and releases calls that still hang.
5. If the block did not fail by itself, faults without an effect raise `PlanInvalid`.

## Usage

```python
from velopt.measurement import Fault, FaultPlan


class Service:
    def load(self):
        return b"0123456789"


def load_twice(service):
    try:
        return service.load()
    except ConnectionError:
        return service.load()


service = Service()
with FaultPlan(Fault("load", "error"), Fault("load", "cut", calls=(2,))) as plan:
    plan.patch(service, "load")
    print(load_twice(service))  # half of the data: the client should have checked its length
for effect in plan.effects:
    print(effect.call, effect.fault.kind, effect.what)
```

| Kind | Effect | Options |
|---|---|---|
| `error` | raises instead of calling | `error` |
| `delay` | waits, then calls | `seconds` |
| `hang` | waits, then raises `HangEnded` | `seconds` as the limit |
| `cut` | returns the first part of the result | `keep` |
| `corrupt` | returns a changed result | `change` for types other than bytes, text and numbers |

## Benchmark

```bash
velopt bench measurement.fault_injection --quick
```

Clients read through a cache, so some planned faults are never reached. Both variants must return
the same values; `accepted_without_effect` counts the runs that passed without having tested
anything.

## Time complexity

O(faults) for each call of a wrapped function.

## Space complexity

O(effects) while the plan is alive.

## Trade-offs

- It is for tests and trial runs, not for a live service: every call of a wrapped function takes a
  lock and draws random numbers.
- It breaks things at the points you name. Killing a process or cutting a network needs other tools.
- For one single failing call, a small stub is enough, if the test also checks that it was called.

## Limitations

- Code that copied a reference before `patch` (`from module import name`) keeps the original.
- A hang of a plain function occupies its thread until the limit or the end of the plan. In `async`
  code it ends by the limit or by cancellation.
- `cut` needs a result with a length and slices. `corrupt` cannot change other types without
  `change`; such a fault has no effect, and the plan is invalid.
- With `rate`, a short run may miss all calls. That also makes it invalid.
- `PlanInvalid` is an `AssertionError`. An exception of the block is never replaced by it.
- A plan is used once. `ValueError` for impossible faults, `RuntimeError` for `patch` outside of the
  block.
- The proof covers faults made by this plan. A fault made from outside the process, such as a killed
  session, a lock, a pause or a restart, needs proof from the target itself: its log, a new start
  time or the number of statements that waited. Without it the test may have tested nothing.

## Tests

`tests/measurement/fault_injection` covers every kind on plain and `async` functions, the proof,
faults that miss, restoring of modules, classes and instances, determinism over threads, release of
hanging threads, and errors of the block itself.
