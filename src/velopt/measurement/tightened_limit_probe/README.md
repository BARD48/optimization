# Tightened limit

`measurement.tightened_limit_probe`

## Problem

A transaction that is idle for more than a minute will be ended, a worker without a heartbeat will
be replaced. Is a minute enough? Somebody looks at the running system ten times and sees silences
of two seconds. The silence of 35 seconds, once an hour, is between two looks, and it is the one
that matters.

## When to use it

- A time limit that ends or replaces something is about to be introduced or lowered.
- The usual load can be run in a test system, with another value for the limit.
- Firing can be counted: log lines, errors, a counter of the server.

## Approach

Do not measure the silences; let the limit do it. Set it ten times lower than planned and run the
load. If it never fires, the longest silence is at least ten times below the plan. Then break the
limit once on purpose, to prove that it would have fired.

## Baseline implementation

[baseline.py](baseline.py) looks at the length of the present silence in regular steps and compares
the longest one seen with the plan.

## Optimized implementation

[optimized.py](optimized.py), the function `margin_probe`:

1. Computes the tight limit: `planned / factor`.
2. Runs `load(limit)` and takes the number of times it fired.
3. Runs `violate(limit)`, which must make it fire, and checks that the violation really took longer
   than the limit.
4. Says `True` if the first number is zero and the second is not, `False` if the limit fired under
   the load, and `None` if the evidence is incomplete: the limit is not in force, or the load ran
   too briefly.

## Usage

```python
import time

from velopt.measurement import margin_probe


def run(silences, limit):
    """Stands for your system with the limit in force: how often did it fire?"""
    fired = 0
    for silence in silences:
        time.sleep(min(silence, limit * 1.5))
        fired += silence > limit
    return fired


verdict = margin_probe(
    lambda limit: run([0.001] * 40, limit),
    lambda limit: run([limit * 2], limit),
    planned=1.0,
    factor=2,
    min_seconds=0.02,
)
print(verdict.proven, "-", verdict.reason)
```

| `proven` | Meaning |
|---|---|
| `True` | no silence of the load came within `factor` of the planned limit |
| `False` | at least one did: raise the limit or find the silence |
| `None` | nothing was proven; `reason` says what is missing |

## Benchmark

```bash
velopt bench measurement.tightened_limit_probe --quick
```

Made-up workers with a known longest silence, in made-up time. Both ways must accept the workers for
which the limit is safe; `unsafe_limits_called_safe` counts the others.

## Time complexity

One run of the load and one violation.

## Space complexity

O(1).

## Trade-offs

- The tight limit ends real work when it fires. Use a test system or a copy of the load.
- It says that there is room, not how long the longest silence is. Repeat with other factors to
  narrow it down.
- If every silence can be recorded where it happens, its histogram tells more: see
  `measurement.mergeable_histogram`.

## Limitations

- **It proves something about the load that ran.** A silence that needs a rare input or a full disk
  does not appear unless the load contains it. Run it as long as the rarest case needs.
- `load` and `violate` must use the mechanism that will be used later, with only the value changed.
- A limit that is much too tight can change the behaviour of the system. If it fires at once, try a
  smaller factor.
- Errors of `load` and `violate` are passed on. `ValueError` for impossible limits and negative
  counts.
- Keeps no state; safe for threads if the two functions are.

## Tests

`tests/measurement/tightened_limit_probe` covers all three verdicts with a made-up clock, limits
that are not in force, violations and loads that are too short, errors and wrong values.
