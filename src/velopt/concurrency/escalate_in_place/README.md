# Escalate in place

`concurrency.escalate_in_place`

## Problem

A run that uses a cheap option fails several times in a row. The usual answer is to start it again
with a stronger one, which throws away everything the run had already found out and pays for it
again at the higher price.

## When to use it

- A run has many steps and keeps a state that another option can continue from.
- There is a cheaper and a stronger option, and the need for the stronger one shows only on the way.

`cheap_then_full` checks one result and redoes it fully, `effort_router` chooses the option before
the start, and `changed_retry` starts a failed run again with one setting changed; this changes the
option in the middle of a run and keeps what the run has found out.

## Approach

Count failed or repeated steps in a row. At the limit, copy the state, check the copy, and go on
with the next option. Progress resets the count.

## Baseline implementation

[baseline.py](baseline.py) starts again from an empty state with the next option.

## Optimized implementation

[optimized.py](optimized.py): `Escalator.run(step, state)` records the option of every step and
ends with `done`, `nothing stronger`, `state rejected` or `step limit`.

## Usage

```python
from velopt.concurrency import Escalator, StepReport


def step(option, found):
    if option == "small" and found:
        return StepReport(failed=True)
    found.append(option)
    return StepReport(done=len(found) == 2)


result = Escalator(["small", "large"], after=1).run(step, [])
assert result.done and result.state == ["small", "large"]
```

## Benchmark

```bash
velopt bench concurrency.escalate_in_place --quick
```

A list of tasks in which a few late ones are too hard for the cheap option. Steps and a made-up
cost, five per strong step, are reported.

## Time complexity

One copy of the state per switch, besides the steps.

## Space complexity

The state twice at a switch, and the marks seen.

## Trade-offs

- A state spoiled by the weak option is carried along; `check` can only refuse what it can see.
- If the weak option rarely fails, both ways cost the same.
- Some strong options do better from a clean start than from another's state.

## Limitations

- One way only within a run; the next run starts with the weakest option again.
- A step that raises ends the run with that error; report failures in `StepReport`.
- `copy.deepcopy` by default: give `copy` for states that cannot be copied this way.
- Synchronous; an instance is stateless between runs.

## Tests

`tests/concurrency/escalate_in_place` covers the trigger and its reset, repeats, the copy and its
check, each way a run ends and equality with restarting.
