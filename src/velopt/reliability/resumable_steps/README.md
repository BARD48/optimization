# Resumable steps

`reliability.resumable_steps`

## Problem

A long job is interrupted by a crash, a deployment or a failing step near its end, and starts again
from the beginning. If interruptions come more often than the job is long, it never finishes.

## When to use it

- A job consists of steps that each take noticeable time: download, convert, compute, publish.
- The result of a step is small, or can be stored somewhere and passed on as a path or a key.

## Approach

Write down the result of every step before the next one starts. When the job is run again, skip what
is done and hand the stored result to the first step that is not. Limit how often the same step may
be begun, so that a step which kills its process does not do so for ever.

## Baseline implementation

[baseline.py](baseline.py) calls the steps one after the other and keeps nothing.

## Optimized implementation

[optimized.py](optimized.py) keeps one row per job in an SQLite file: the names of the finished
steps, the last result and the number of attempts at the current step.

1. The stored names must be the beginning of the given steps, and the input must be the same as at
   the start. Otherwise the code or the input has changed in between, and `PlanChanged` is raised.
2. Before a step, its attempt is counted on the disk, so that a step that kills the process is
   counted too.
3. The step gets a fresh copy of the last result, read from JSON. A job that was never interrupted
   therefore sees the same values as one that was.
4. After the step, its name and result are written in one transaction and the count starts again.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import StepLog

steps = [
    ("read", lambda path: {"path": path, "lines": 3}),
    ("count", lambda state: state["lines"] * 2),
]
with tempfile.TemporaryDirectory() as folder:
    with StepLog(Path(folder) / "steps.db") as log:
        print(log.run("job-1", steps, "input.txt"))
        print(log.run("job-1", steps, "input.txt"))  # runs nothing, same result
        log.forget("job-1")
```

Run the example with `velopt demo reliability.resumable_steps`.

## Benchmark

```bash
velopt bench reliability.resumable_steps --quick
```

A job is interrupted twice and run again until it is complete. The final results must be equal.
`steps_run` counts the steps that were begun. The data sets differ in the length of the steps.

## Time complexity

For n steps: O(n) steps for a job that is not interrupted, plus one step per interruption. The
baseline repeats up to n steps per interruption. Each step adds two small transactions.

## Space complexity

One row per job with the last result. Results of earlier steps are not kept.

## Trade-offs

- Every step pays for two writes to the disk, also when nothing is ever interrupted. For steps that
  are shorter than such a write, starting over is cheaper; group small steps.
- The more is done in one step, the more is lost by an interruption.

## Limitations

- **Steps must be repeatable.** A step can run a second time if the process dies after its work and
  before the write.
- Results are JSON; `TypeError` otherwise. Keep large results in a file and pass its path on.
- Renaming, reordering or inserting steps before the finished ones raises `PlanChanged` for running
  jobs. Finish or `forget` them first. Adding steps at the end is possible.
- `TooManyAttempts` is raised when one step was begun `max_attempts` times without finishing.
- One worker per job at a time. The second of two workers gets a `RuntimeError` when it writes; to
  prevent this, take jobs from a queue with leases.
- Use one `StepLog` per thread. `run` blocks; in a coroutine, open and use the log inside one
  function given to `asyncio.to_thread`.

## Tests

`tests/reliability/resumable_steps` interrupts a job in and after each step and compares the final
result, kills a real process in the middle of a step, and checks the limit on attempts, changed
plans and inputs, two workers on one job, and that repeated runs do nothing.
