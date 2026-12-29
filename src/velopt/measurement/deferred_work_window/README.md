# Window for deferred work

`measurement.deferred_work_window`

## Problem

A new version returns faster, because it puts its writes into a buffer. The buffer is flushed a
moment later by somebody else. Whoever measures until the call returns sees the gain and not the
bill. Garbage collection, index updates and background tasks hide in the same way.

## When to use it

- The operation starts work that goes on after it returned.
- The use is visible in a counter: processor time, bytes written, pages, requests sent.
- Two versions differ in *when* they do their work.

## Approach

Keep reading the counter for a while after the call. Take off what the system uses when nothing is
done, measured over a window of the same length. Look at the end of the window: if it is still
busy, the window was too short and the cost is unknown.

## Baseline implementation

[baseline.py](baseline.py) reads the counter before the call and when it returns.

## Optimized implementation

[optimized.py](optimized.py), the function `settled_cost`:

1. Reads the counter over an idle window, in slices.
2. Runs the operation once and notes what was used when it returned.
3. Reads the counter over a second window with the same slices.
4. Takes off the idle rate for the time that passed.
5. If one of the last `quiet` slices used more than the busiest idle slice, `settled` is `False`,
   `cost` is `None` and `reason` names the slice.

## Usage

```python
import threading

from velopt.measurement import settled_cost

written = 0


def write(count):
    global written
    written += count


def save():
    write(100)
    threading.Timer(0.05, write, [900]).start()  # the flush comes later


result = settled_cost(save, lambda: written, window=0.3)
print("cost:", result.cost, "- before it returned:", result.during)
print("per slice:", result.slices)
```

For processor time pass `time.process_time` as `read`, with a `tolerance` of a few of its steps.

| Field | Meaning |
|---|---|
| `cost` | the whole use, or `None` if the window was too short |
| `during`, `later` | before the call returned, and after it |
| `settled`, `reason` | whether the end of the window was quiet |
| `slices`, `idle_slices` | the use per slice after the call and in the reference |

## Benchmark

```bash
velopt bench measurement.deferred_work_window --quick
```

Operations with a known cost in made-up time, half of them with delayed work. The others must cost
the same in both variants; `cost_found_pct` compares the sum with the truth.

## Time complexity

One call of the operation, two windows and two readings of the counter per slice.

## Space complexity

O(slices).

## Trade-offs

- It takes far longer than the call. For work that is finished when the call returns, that time is
  wasted.
- Noise in the idle use is noise in the result. Run the operation many times inside `run` when one
  call costs less than the system uses in a slice.
- When the time of the deferred work does not matter, only that it is over, waiting for empty
  queues is quicker: see `measurement.idle_between_arms`.
- With several runs, the idle rate can be the median over the idle windows of all runs
  (`idle_slices`), so that one burst in the background is not charged to a single run.

## Limitations

- **Work that starts after the end of the window is not seen**, and nothing shows it. A flush every
  minute needs a window of more than a minute.
- The system must be idle at the start. Old work in the reference window makes the idle use too
  high and the cost too low.
- The counter covers what it covers: processor time of this process says nothing about the
  database behind it.
- `cost` can come out slightly below zero when the idle use varies. It is not hidden.
- `ValueError` for a counter that goes backwards and for impossible limits. Errors of the operation
  are passed on.
- It sleeps in the calling thread. In an event loop, call it with `asyncio.to_thread`.

## Tests

`tests/measurement/deferred_work_window` plants late work at known moments in made-up time and
covers the idle use, windows that are too short, clocks that overshoot, resets and errors.
