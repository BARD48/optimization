# Persisted limits

`reliability.persisted_limits`

## Problem

A service finds out by refusals what the other side accepts: the largest batch, the number of calls
at once. It adapts, and all is well until the next restart. Then every instance begins with the
configured value and runs into the same refusals again. With frequent deployments that never ends.

## When to use it

- Limits are learned at run time and learning costs failed requests.
- Processes are restarted often, or several instances talk to the same other side.

## Approach

Write what was learned to a small file, with a time at which it expires. After a start, begin with
that value. Treat the file as a hint and not as the truth: whatever is stale, damaged or above the
configured ceiling is ignored, and a hint from another instance may only make a limit stricter.

## Baseline implementation

[baseline.py](baseline.py) keeps the learned values in a dictionary.

## Optimized implementation

[optimized.py](optimized.py):

1. Each instance writes only its own file, `<folder>/<instance>.json`, so no two processes ever
   change the same one and no lock is needed.
2. A write goes to a second file that then replaces the first in one step.
3. `get` returns the smallest of the ceiling, the own value and those of the others, as long as they
   are fresh. Because it is a minimum, a value from elsewhere can never loosen a limit.
4. `learn` replaces the own value in both directions, so an instance can find its way up again, up
   to the ceiling. The file is written only if the value changed or half its time is over.
5. Errors of the file system are kept in `problem` and not raised. The next `learn` tries again.

## Usage

```python
import tempfile
from velopt.reliability import LearnedState

with tempfile.TemporaryDirectory() as folder:
    limits = LearnedState(folder, "web-1", {"batch": 1000}, ttl=6 * 3600)
    limits.learn("batch", 400)  # after a refusal

    limits = LearnedState(folder, "web-1", {"batch": 1000})  # the process was restarted
    print(limits.get("batch"))

    other = LearnedState(folder, "web-2", {"batch": 1000})
    print(other.learn("batch", 700))  # 400: web-1 knows better
```

Call `refresh` every minute or so to hear from the others. Run the example with
`velopt demo reliability.persisted_limits`.

## Benchmark

```bash
velopt bench reliability.persisted_limits --quick
```

A client talks to servers with unknown limits and is restarted several times. Both variants must
deliver the same requests and end with the same limits. The figure to look at is `refused`.

## Time complexity

`get` is O(i) for i instances and stays in memory. `learn` writes one small file at most. `refresh`
reads one file per instance.

## Space complexity

One small file per instance, and its content in memory. Files of instances that have been silent for
twice the `ttl` are deleted.

## Trade-offs

- Each lesson that is new costs a write to the disk. If values change with every request, round them
  or save them less often.
- If the other side gets more generous, the old limit is kept until it expires or `learn` is called
  with a larger value. A short `ttl` finds out sooner and pays with a few more refusals.
- One instance that learned something wrong slows down all the others until its value expires.
- If learning costs nothing, or restarts are rare, memory is enough.

## Limitations

- Only for limits where smaller is safer. For a minimum, such as a waiting time, store its inverse.
- The folder must hold nothing else: old `.json` files in it are deleted.
- An instance name must stay the same over a restart, and two running processes must not share one:
  each would overwrite the lessons of the other.
- Instances on several machines need a shared folder with an atomic rename.
- `ValueError` for a name, `ttl`, ceiling or value that makes no sense, `KeyError` for a limit
  without a ceiling. Nothing is raised for a folder that is missing, full or read-only: look at
  `problem`.
- Expiry uses the wall clock. If it jumps ahead, lessons are forgotten early; times that lie too far
  in the future are ignored.
- Thread-safe. `learn` and `refresh` block for a moment on the disk.

## Tests

`tests/reliability/persisted_limits` restarts instances, feeds them many kinds of damaged files,
lowers ceilings, breaks the folder and the write, and lets threads learn at the same time.
