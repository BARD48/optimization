# Unchanged control

`measurement.unchanged_control`

## Problem

The new version is measured after the old one. In between the machine got warm, a neighbour went
home, or the service behind it answers slower than in the morning. Dividing "after" by "before"
gives all of that to the change.

## When to use it

- The arms cannot be alternated closely, for example because switching needs a restart.
- The cost depends on something outside your control: a shared machine, a remote service.
- There is some work of the same kind that the change cannot affect.

This compares the versions with a control of the same kind, which may be a remote service. Take
`reference_work` to find out whether one machine kept its speed during a single run.

## Approach

Measure the control in every window, next to the cost of interest. Compare cost divided by control,
or leave out the windows in which the control moved. No control, no verdict.

## Baseline implementation

[baseline.py](baseline.py) divides the medians of both arms.

## Optimized implementation

[optimized.py](optimized.py):

1. A `ControlledWindow` holds the cost and the control of the same stretch of time.
2. Each cost is divided by its own control, so a drift within an arm is removed too.
3. The medians of both arms are compared; single odd windows do not count.
4. With `max_shift`, windows whose control is too far from the usual level are left out.
5. If too few windows remain, `ratio` is `None` and `reason` says why.

## Usage

```python
from velopt.measurement import ControlledWindow, adjusted_ratio

# (cost of the changed step, cost of a step the change does not touch), in the same window
before = [ControlledWindow(100, 10), ControlledWindow(104, 10.4), ControlledWindow(98, 9.8)]
after = [ControlledWindow(120, 12), ControlledWindow(118, 11.8), ControlledWindow(125, 12.5)]

result = adjusted_ratio(before, after)
print(f"raw {result.raw:.2f}, control {result.drift:.2f}, adjusted {result.ratio:.2f}")

print(adjusted_ratio(before, after, max_shift=0.05).reason)
```

| Field | Meaning |
|---|---|
| `ratio` | after / before with the drift taken out, or `None` |
| `raw` | after / before as measured |
| `drift` | the control after / before |
| `used`, `void` | windows that counted, windows left out |

## Benchmark

```bash
velopt bench measurement.unchanged_control --quick
```

Made-up comparisons with a known effect. On a steady machine both ways must give the same verdicts.
`wrong_verdicts` counts the errors in the other half, where the speed drifts.

## Time complexity

O(n log n) for n windows, because of the medians.

## Space complexity

O(n).

## Trade-offs

- The control costs time in every window, and its own noise is added to the result. On a steady
  machine the raw ratio is the more precise one.
- Alternating the arms, as in `measurement.mirrored_order`, removes slow drift without a control.
  Do both when you can.
- A change of code that comes with a change of settings is better split by a third arm, the new
  code with the old settings: old to third is the code's share, third to new that of the settings.
- `max_shift` gives cleaner figures and throws measurements away. Under steady drift it leaves
  nothing, which is the right answer.

## Limitations

- **The change must not affect the control.** A control that shares a cache, a pool or a processor
  budget with the changed part hides an effect or makes one up.
- The cost has to follow the control in proportion. A control that waits for the disk says nothing
  about work that waits for the processor.
- `ValueError` for a cost that is not a positive number and for impossible limits. A control that
  is missing, zero, negative or not a number makes its window void.
- A pure function; safe for threads.

## Tests

`tests/measurement/unchanged_control` removes seeded drift between and within arms, keeps a true
effect, and covers missing controls, voided windows, too few windows and wrong values.
