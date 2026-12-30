# Heartbeat file

`reliability.heartbeat_file`

## Problem

The health check of a worker starts a Python interpreter, imports the whole application and asks it
something. That costs a noticeable share of a CPU and a lot of memory, every few seconds, for as long
as the worker lives. And it proves the wrong thing: a new process can import the code while the
loop of the old one has been stuck for hours.

## When to use it

- A worker, scheduler or consumer without a port of its own has to be watched.
- The watcher runs on the same machine or in the same container.

## Approach

The loop touches a file in every round. The checker compares the age of the file with a limit. One
line of shell is enough for that.

## Baseline implementation

[baseline.py](baseline.py) starts an interpreter that imports modules, standing for an application,
and then looks at the same file.

## Optimized implementation

[optimized.py](optimized.py):

1. `beat(path)` sets the time of the file with a single system call. If the file is missing, it is
   created without emptying one that another process creates at the same moment.
2. `is_alive(path)` is true if the age is between a small tolerance for clock corrections and
   `MAX_AGE`. A missing file, or one from the future, is not alive.
3. `shell_check(path)` returns the same check as a line of shell with the same limits. `BEAT_EVERY`,
   `MAX_AGE` and the shell line come from one place, so that they cannot drift apart.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import beat, is_alive, shell_check

path = Path(tempfile.gettempdir()) / "velopt-example.beat"
for item in ["a", "b"]:  # the loop of the worker
    beat(path)
print(is_alive(path), is_alive(path.with_name("no-such.beat")))
print(shell_check("/tmp/worker.beat"))
path.unlink()
```

The health check of a container is then this line, and no Python starts at all:

```sh
at=$(stat -c %Y /tmp/worker.beat) && age=$(( $(date +%s) - at )) && [ "$age" -ge -5 ] && [ "$age" -le 30 ]
```

Run the example with `velopt demo reliability.heartbeat_file`.

## Benchmark

```bash
velopt bench reliability.heartbeat_file --quick
```

Every variant judges the same files: fresh, old, missing and from the future. The answers must be
equal. The line of shell is left out where no POSIX shell is found.

## Time complexity

O(1) for a beat and for a check.

## Space complexity

O(1). The file is empty.

## Trade-offs

- It proves that the loop gets around, not that its work succeeds. Beat only after a round that did
  something useful if you want to know that.
- A loop that is busy longer than `MAX_AGE` with one item looks dead. Beat between its parts, or
  raise the limit.
- For a service with a port, an HTTP endpoint says more. Then this file is only useful for its
  background loops.

## Limitations

- **Beat from inside the loop.** A thread or task that only beats goes on while the loop hangs.
- It uses the wall clock, since writer and checker are different processes. When the clock is set
  forward, a healthy loop can look dead until its next beat.
- The folder must exist and be writable; `beat` raises `OSError` otherwise. A folder in memory, such
  as `/tmp` or `/run` in many containers, avoids writes to the disk.
- `stat -c` is found on Linux, both GNU and BusyBox, but not on macOS. On Windows use `is_alive`.
- The shell compares whole seconds. `shell_check` raises `ValueError` for a limit below one second.
- Delete the file at the start of the worker if it could survive a restart, or the first check may
  see the last beat of the previous run.

## Tests

`tests/reliability/heartbeat_file` checks ages around both limits, missing and unreadable files,
times in the future and kept content. It runs the shell line where a shell exists and compares its
verdict with `is_alive`, and makes sure that the line in this file, the constants and the code say
the same.
