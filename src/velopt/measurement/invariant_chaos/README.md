# Chaos with invariants

`measurement.invariant_chaos`

## Problem

Fault tests check single cases that somebody has thought of: write, crash, read. The mistakes sit in the
combinations: delete something after a compaction and then crash, or crash twice. Nobody writes these
down, because whoever thinks of them has already avoided the mistake.

## When to use it

- A component keeps state and must survive faults: a queue, a cache, a store, a pool, a retry rule.
- You can say what must always hold: nothing confirmed is lost, no slot is taken twice, never more than n.
- It runs in memory, or fast enough for thousands of steps.

## Approach

Draw operations and faults at random from a seed. Check the invariants after each step. When one breaks,
replay the sequence with parts left out, as long as the same invariant still breaks, and report what is
left.

## Baseline implementation

[baseline.py](baseline.py) plays a few sequences written by hand and checks the invariants at the end.

## Optimized implementation

[optimized.py](optimized.py):

1. A step is the name of an action and a seed for its random numbers. So a step does the same thing
   again, even when others before it are left out.
2. Each run gets a new system from `make`, and a seed of its own, which is reported.
3. An invariant that returns `False` or raises is broken. An action that raises has failed as well.
4. The steps up to the failure are played again. If they pass now, the failure is reported as not
   repeatable: a clock, a thread or a global is involved.
5. Shortening leaves out halves, quarters and at last single steps, until none can go. A shorter sequence
   counts only if it breaks the same invariant in the same way.
6. The number of runs, steps, replays and the time are limited.

## Usage

```python
from velopt.measurement import replay_steps, run_chaos


class Slots:
    def __init__(self):
        self.free, self.used = 3, 0

    def take(self):
        if self.free:
            self.free, self.used = self.free - 1, self.used + 1

    def fail_while_used(self):  # the mistake: the slot is not given back
        self.used = max(0, self.used - 1)


operations = {"take": lambda slots, pick: slots.take()}
faults = {"worker dies": lambda slots, pick: slots.fail_while_used()}
invariants = {"no slot is lost": lambda slots: slots.free + slots.used == 3}

report = run_chaos(Slots, operations, faults, invariants, seed=1, runs=20)
print(report.failure)

slots = Slots()  # the same steps again, for a test that stays
replay_steps(slots, {**operations, **faults}, report.failure.steps)
assert slots.free + slots.used == 2
```

`pick` is a `random.Random`: take keys, sizes and choices from it, and from nowhere else.

## Benchmark

```bash
velopt bench measurement.invariant_chaos --quick
```

A small store with a log and a snapshot is tested without and with three planted mistakes.
`mistakes_found` counts those that each way finds.

## Time complexity

O(runs × steps) actions and checks, and about O(n log n) to O(n²) more to shorten a failure of n steps.

## Space complexity

One system and one sequence at a time.

## Trade-offs

- Random steps find mistakes that need few steps in an unlucky order. A mistake that needs one certain
  value out of millions will hardly be met: let the actions prefer small ranges and repeated keys.
- It does not replace the known cases. Those say what is meant, and fail with a better message.
- The invariants are the work. One that is too weak finds nothing;
  [mutation_check](../mutation_check/README.md) shows whether a check can fail at all.

## Limitations

- One thread, one step after the other. It finds bad orders, not races within a step.
- The system must do the same for the same steps. Inject clocks and random numbers.
- Actions must be harmless when they do not fit the state, such as a delete of an absent key.
- An action that hangs is not interrupted; the limit of time is checked between steps.
- Changing the names, the number of operations or `steps` changes what a seed means. Keep the
  shortened steps, not only the seed.
- `ValueError` for impossible arguments. Exceptions of `make` and `close` pass through. For coroutines
  let the system hold an `asyncio.Runner`.

## Tests

`tests/measurement/invariant_chaos` finds planted mistakes in a store, checks that the shortened sequences
still fail and that no step can be left out, that seeds repeat, that systems are closed, and covers
failures that do not repeat, all limits, and the time on a clock of its own.
