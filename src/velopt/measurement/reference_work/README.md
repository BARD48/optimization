# Reference work

`measurement.reference_work`

## Problem

Version A is measured before lunch and version B after it. In between the laptop has got warm, a
backup has started, or a neighbour on the same host has woken up. B is slower, and nothing in the
figures says that every program was slower at that time.

## When to use it

- Runs are long, or lie hours or days apart, so that they cannot be interleaved.
- The machine is shared, or changes its speed with heat or power.
- Results are stored and compared later.

This judges a single run by the speed of the machine it ran on. Take `unchanged_control` to compare
two versions when the drift may lie outside the machine, for example in a service that both call.
If every run has a reading of the speed, `measurement.speed_covariate` corrects for it instead of
discarding runs.

## Approach

Keep a small piece of work that never changes. Time it right before and right after each run and
store both times with the result. If they differ by more than a bound, the machine changed during
the run, and the run does not count.

## Baseline implementation

[baseline.py](baseline.py) times the run and trusts the machine.

## Optimized implementation

[optimized.py](optimized.py):

1. `fixed_work` is pure computation with a known answer. If the answer is wrong, other work was
   timed, and that is an error. It has a version number that is stored as well.
2. `seconds()` does it several times and takes the fastest, because interruptions only add time.
3. `run(function)` measures the reference, the function, and the reference again. The reference
   lies outside of the measured time.
4. The record has `drift`, `valid` and `relative`, the time in units of the reference work.
5. `comparable(a, b)` says whether two valid runs met a machine of the same speed.

## Usage

```python
from velopt.measurement import ReferenceWork, comparable

reference = ReferenceWork(max_drift=0.5)
first = reference.run(lambda: sum(range(100_000)))
second = reference.run(lambda: sum(range(100_000)))
print(first.result == second.result, first.seconds > 0)
print("valid:", first.valid, second.valid, "comparable:", comparable(first, second))
```

| Name | Meaning |
|---|---|
| `max_drift` | accepted difference between before and after; default 0.1 |
| `repeats` | how often the reference is timed on each side; the fastest counts |
| `work`, `version` | your own reference work, and a number to change with it |
| `record.before`, `record.after` | store them with the result |

## Benchmark

```bash
velopt bench measurement.reference_work --quick
```

The same job runs many times on a simulated machine whose speed changes now and then. Both ways
must report the same time for every run. `worst_error_pct` is the farthest an accepted time lies
from the true one, `extra_work_pct` what the reference work adds.

## Time complexity

A constant time for each run: 2 × `repeats` times the reference work.

## Space complexity

O(1).

## Trade-offs

- It costs time, and invalid runs have to be repeated. For short runs use
  `measurement.mirrored_order` instead, which compares neighbours in time.
- It detects a change, it does not correct one. `relative` is a rough guide between machines, not
  a correction, because no two kinds of work slow down alike.
- On a noisy machine a tight bound rejects almost everything. Measure the usual drift first.

## Limitations

- **It sees only what slows down computation.** A slower disk, network or memory needs reference
  work of that kind: pass `work` and give it a `version` of its own.
- A disturbance that begins and ends within the run leaves no trace before or after it.
- `fixed_work` depends on the Python version as well. Compare runs of one interpreter.
- `RuntimeError` for a wrong answer of `fixed_work`, or a clock too coarse to time the work.
  `ValueError` for `max_drift` not above 0 or `repeats` below 1.
- An error of the function is passed on without a record.
- Synchronous. Other threads that work meanwhile disturb the reference, as they disturb the run.

## Tests

`tests/measurement/reference_work` uses a simulated machine to cover steady, slowing and recovering
speeds, the exact bound, what lies inside of the measured time, versions, errors, and the constant
answer of the work.
