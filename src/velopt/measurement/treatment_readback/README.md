# Treatment read back

`measurement.treatment_readback`

## Problem

"The new setting makes no difference." Perhaps it was never in effect: the server caps it, an
environment variable wins, a reload brought the old file back, or it is read only at the next start.
Two arms with the same setting always look equal.

## When to use it

- The arms of a comparison differ in a setting: a pool size, a flag, a planner option.
- The setting is applied by another process, or somebody else can change it during the run.
- A result of "no difference" would end the discussion.

## Approach

Ask the part that uses the setting for the value in effect, at the start, during the arm and at the
end. If one answer is wrong or missing, the arm does not count.

## Baseline implementation

[baseline.py](baseline.py) applies the setting and trusts it.

## Optimized implementation

[optimized.py](optimized.py), the context manager `verified_arm`:

1. Applies the setting, if `apply` is given, and reads it back at once.
2. `check()` reads it again whenever the workload calls it, and returns whether it still fits.
3. The value is read once more at the end, also after an exception.
4. A wrong value, a failed reading, too few checks or a failed block make the arm void, with the
   reasons in `problems`.

## Usage

```python
from velopt.measurement import verified_arm

server = {"pool": 5}  # stands for a real server with a way to ask for its settings

with verified_arm(20, lambda: server["pool"], apply=lambda size: server.update(pool=size)) as arm:
    for batch in range(3):
        ...  # send a batch of requests
        arm.check()

print("valid:", arm.valid, arm.problems)
```

| Argument | Meaning |
|---|---|
| `expected` | the setting of this arm |
| `read` | returns the value in effect |
| `apply` | puts the setting into effect; optional |
| `min_checks` | how many checks the arm needs while it runs; 1 by default |
| `same` | compares two values; `==` by default |

## Benchmark

```bash
velopt bench measurement.treatment_readback --quick
```

Arms on a made-up service that ignores, caps or resets the setting of some of them. Both ways must
keep the same sound arms; `wrong_arms_accepted` counts the others.

## Time complexity

One reading at the start, one at the end and one for each check.

## Space complexity

O(1); at most 20 problems are kept.

## Trade-offs

- Every check is a small request to the system under test. Check after batches, not after each
  request, and equally often in all arms.
- If the arms are chosen per request inside one program, see `measurement.request_switch`.
- For a setting that the measured code takes as a plain argument there is nothing to read back.

## Limitations

- **`read` must ask the part that applies the value.** Reading the file or variable that was just
  written proves nothing.
- A change that is undone between two checks is not seen.
- The former setting is not put back at the end; each arm applies its own.
- `read` is an ordinary function. An async client needs a synchronous way to ask.
- An error of `apply` is passed on and the block does not run. Errors of `read` and `same` make the
  arm void. `ValueError` for a negative `min_checks`.
- Not thread-safe: check from the thread that runs the arm.

## Tests

`tests/measurement/treatment_readback` covers a setting that is ignored, capped, changed in the
middle and changed at the end, failed readings, missing checks, a failing block and reuse.
