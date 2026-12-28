# Checks before the first request

`reliability.fail_first_guard`

## Problem

A program starts although its database schema is old, a key is missing or a directory is read-only.
It looks healthy and takes requests, and each one that needs the missing part fails. Fixing the
first problem and starting again shows the second one.

## When to use it

- A service or a job depends on things that are set up elsewhere: databases, keys, files, programs.
- Something watches the exit status: a supervisor, a container platform, a deployment script.

## Approach

Give every precondition a name and a check. Run all of them before the first request, each with a
time limit, and show all problems together. If a required one failed, end with a status other than
zero. If an optional one failed, start, and say what is missing.

## Baseline implementation

[baseline.py](baseline.py) starts at once. Requests use the components they need and fail when one
is missing.

## Optimized implementation

[optimized.py](optimized.py):

- `check_startup(checks)` runs them in the given order and returns a `StartupReport` with
  `problems`, `degraded` and `ready`. Each check runs in a thread, so a hanging one ends at its
  limit.
- `exit_unless_ready(checks)` prints the report when something is wrong, and raises `SystemExit`
  when a required check failed.
- Nothing secret is printed: of an exception only the type is shown, unless it is a `CheckFailed`,
  whose text you wrote for the purpose. Values passed as `secrets` are masked everywhere.

## Usage

```python
import shutil
import tempfile

from velopt.reliability import Check, CheckFailed, exit_unless_ready


def free_space():
    if shutil.disk_usage(tempfile.gettempdir()).free < 1000:
        raise CheckFailed("the disk for temporary files is full")


def search_index():
    raise CheckFailed("no index yet")


report = exit_unless_ready(
    [
        Check("temporary files", free_space, hint="Clean up, or set TMPDIR."),
        Check("search", search_index, required=False, timeout=2),
    ]
)
search_works = "search" not in {finding.name for finding in report.degraded}
print("search available:", search_works)
```

Run the example with `velopt demo reliability.fail_first_guard`.

## Benchmark

```bash
velopt bench reliability.fail_first_guard --quick
```

A deployment with a few missing components gets some traffic. Both ways must find the same
components. Reported is how many requests failed until then.

## Time complexity

O(number of checks), at most the sum of their time limits.

## Space complexity

One short text for each check, and one thread at a time.

## Trade-offs

- The start takes longer by the time of the checks.
- A required check on something that is only down for a moment keeps the program from starting.
  Require what cannot be missing at all; let the rest degrade and recover.
- All instances that start together ask the same components at the same time.

## Limitations

- It says how things are at the start, and nothing about an hour later.
- A check that hangs leaves a daemon thread behind. It does not keep the process alive, but what it
  holds stays held until it returns.
- Checks run in another thread than the caller: objects tied to a thread must be created inside the
  check. For an async check, pass `lambda: asyncio.run(check())`.
- Masking finds secrets that appear literally. A value that was encoded or cut is not recognised,
  so do not build `CheckFailed` texts from connection strings.
- `ValueError` for two checks with one name, an empty name, or exit status 0.

## Tests

`tests/reliability/fail_first_guard` covers order, completeness, time limits, exit status in a real
process, optional checks, checks that raise anything or return `False`, and secrets in every part
of the report.
