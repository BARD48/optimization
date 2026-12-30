# CPU time beside wall time

`measurement.cpu_and_wall`

## Problem

One look at the clock before a call and one after it gives a single number. On systems whose clock
moves in steps, a short call reads as 0 or as a whole step. And the number does not say whether the
time went into computing or into waiting, which decides what can be improved at all.

## When to use it

- You compare small pieces of code whose single run is short.
- You want to know whether a slow call computes (improve the code) or waits (improve the waiting).
- You need this inside a program or a test, without a benchmark framework.

## Approach

Repeat the call until one sample is long enough for the clocks, and read two clocks: the wall clock
and the CPU clock of the process. If the CPU clock is too coarse for the sample, say "unknown".

## Baseline implementation

[baseline.py](baseline.py) reads `time.time()` before and after one call.

## Optimized implementation

[optimized.py](optimized.py):

1. `cpu_clock_step` watches the CPU clock until it moves, because the step a system claims is not
   always the one it makes.
2. `loops_for` calls the function 1, 4, 16... times until that takes half the wanted sample, and
   works out the loops from there.
3. `measure` runs the loops between two readings of both clocks. `cpu` is `None` unless the sample
   spans several steps of the CPU clock.
4. `Timing.busy` is CPU time divided by wall time.

## Usage

```python
from velopt.measurement import loops_for, measure


def work():
    return sum(range(2_000))


loops = loops_for(work, target_seconds=0.05)
timing = measure(work, loops=loops)
print(timing.loops, "loops, wall seconds a call:", timing.wall)
print("CPU share:", timing.busy)  # None when the CPU clock is too coarse for this sample
```

| `busy` | Meaning |
|---|---|
| about 1 | one thread computes |
| about 0 | the call waits: disk, network, a lock, a sleep |
| above 1 | several threads compute |
| `None` | the sample is too short for this system's CPU clock |

## Benchmark

```bash
velopt bench measurement.cpu_and_wall --quick
```

The calls have a known duration: they compute or wait until a moment has come. Both variants must
measure at least that long, less one step of their own clock. `worst_error_pct` is the distance to
the known duration, `kinds_told` how many calls were recognised as computing or waiting. The
variant with loops takes longer by design; the time is secondary.

## Time complexity

O(loops × the call). Calibration costs about as much as one more sample.

## Space complexity

O(1).

## Trade-offs

- A calibrated sample costs many calls. For something that runs for seconds, call `measure` with one
  loop, or just read the clock.
- The figure is a mean over the loops. It hides a single slow call; use a histogram for that.
- `cpu_clock_step` may take up to a tenth of a second. Call it once and pass `step=` on.

## Limitations

- The CPU clock counts all threads of the process. Work of other threads during the sample is
  included, and work in child processes is not.
- The function must be repeatable: the second call has to do the same work as the first. A cache
  inside it makes every loop but the first one cheap.
- `ValueError` for `loops` below 1 or a target that is not positive. An exception of the function
  passes through.
- Not for coroutines: calling one only creates it.

## Tests

`tests/measurement/cpu_and_wall` replaces the clocks to check the arithmetic exactly, and checks
with the real ones that a known wait shows little CPU, that known computing shows much, and that a
sample too short for the CPU clock is reported as unknown.
