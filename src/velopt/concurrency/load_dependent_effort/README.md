# Effort by load

`concurrency.load_dependent_effort`

## Problem

Every request gets the full, expensive treatment, also when the process is nearly full. Then all
requests become slow, or some have to be refused, although a cheaper answer for the new ones would
have kept the service going.

## When to use it

- A request can be served at several levels of effort, and a lower level is still a useful answer.
- There is a reading that says how near the limit the process is.

Take `effort_router` to choose the effort by how hard a request is, and `adaptive_limit` to choose
how many calls run at once. This technique changes what each new request gets when it is busy.

## Approach

Read the load when a request starts and lower its level by one step for every mark the load has
reached. A step ends only when the load has fallen below a second, lower mark.

## Baseline implementation

[baseline.py](baseline.py) gives every request the level it asks for.

## Optimized implementation

[optimized.py](optimized.py): `EffortGovernor.choose` returns a `GivenEffort` with the level given, the
level asked for, how many steps it was lowered by and the load that was read. `floor` limits the
reduction, `explicit=True` keeps a level that the caller chose on purpose, and `hold` keeps a step
for a minimum time. Running work is not touched.

## Usage

```python
from velopt.concurrency import EffortGovernor, Mark

running = 9
governor = EffortGovernor(
    ["quick", "full"], [Mark(lower_at=0.8, raise_below=0.6)], load=lambda: running / 10
)
choice = governor.choose("full")
assert (choice.level, choice.reduced_by) == ("quick", 1)
```

## Benchmark

```bash
velopt bench concurrency.load_dependent_effort --quick
```

A burst of requests on a few slots with a short queue, in virtual time. The refused requests, the
share served at full effort and the waiting time are reported.

## Time complexity

O(number of marks) per request.

## Space complexity

O(number of levels + number of marks).

## Trade-offs

- Lower effort means a weaker answer. The benchmark counts what is served, not how good it is.
- With a load that never reaches a mark it changes nothing and only costs the reading.
- If the work cannot be made cheaper, only admission control helps (see `waiting_room`).

## Limitations

- Raises `ValueError` for an unknown level, unordered marks or a load that is not a number; an
  error of the load reading reaches the caller.
- Thread-safe. The load is read outside the lock, so two requests may act on readings taken in a
  different order.
- The state changes only when `choose` is called.

## Tests

`tests/concurrency/load_dependent_effort` covers the steps and their hysteresis, the floor, chosen
levels, the hold time with an injected clock, wrong arguments and concurrent callers.
