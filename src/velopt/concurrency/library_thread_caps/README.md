# Thread caps for native libraries

`concurrency.library_thread_caps`

## Problem

Libraries for numbers, vectors and tables start one thread for each core. That is right for a single
program. With eight worker processes on eight cores it makes sixty-four threads, which push each
other off the cores and wait for each other at the end of every step. In a container it is worse:
some libraries see the cores of the whole host, not the two that the container may use.

## When to use it

- Several processes on one host use libraries that start threads of their own.
- A service runs in a container with a CPU quota.
- The program itself runs calls side by side, so that the threads of the library only disturb.

## Approach

Divide the cores that may really be used by the number of processes, and tell the libraries
through the environment variables they read. They read them once, when they are loaded: set them
before the import, or in the environment of a child process.

## Baseline implementation

[baseline.py](baseline.py) starts children with a copy of the environment, as `subprocess` and
`multiprocessing` do.

## Optimized implementation

[optimized.py](optimized.py):

1. `usable_cores()` takes the affinity of the process and the quota of its control group, not the
   number of cores in the machine.
2. `child_environment(processes)` returns a copy of the environment with the share of one child, at
   least 1, in every variable that is missing.
3. `thread_caps(processes)` does the same for the present process while a block runs, and removes
   what it has set at the end.
4. A value that is there already wins. If the user has set `OMP_NUM_THREADS`, the libraries that
   fall back on it are left alone too, because a variable of their own would overrule the user.
5. A library that was imported before does not read the variables again. `thread_caps` finds it in
   `sys.modules`, names it in `too_late` and warns.

## Usage

```python
import subprocess
import sys

from velopt.concurrency import child_environment, thread_caps

# for children: the reliable way
environment = child_environment(processes=4)
code = "import os; print('threads for each library:', os.environ['OMP_NUM_THREADS'])"
subprocess.run([sys.executable, "-c", code], env=environment, check=True)

# for this process: at its very start, around the import
with thread_caps(processes=4, libraries=("some_library",)) as caps:
    pass  # import some_library
print("threads:", caps.threads, "too late for:", caps.too_late)
```

Without `libraries`, the best known ones are looked for.

## Benchmark

```bash
velopt bench concurrency.library_thread_caps --quick
```

Four workers with a stand-in for a native library, which obeys the variable as OpenMP does. All
digests are the same. `library_threads` is the number of threads of all workers together.

## Time complexity

O(variables), once for each process.

## Space complexity

A copy of the environment for each child. Every thread that is not started saves its stack.

## Trade-offs

- If the processes are busy at different times, a fixed share leaves cores idle. With one process at
  work it would have been faster to let the library take all cores.
- A share of 1 switches the parallel work inside the library off. For many small calls that is the
  best choice; for one large matrix it is not.
- A library with a function for the same purpose, usable at any time, is the better way after it has
  been loaded.

## Limitations

- It sets variables; whether a library obeys them is up to the library. The lists cover OpenMP,
  OpenBLAS, MKL, BLIS, NumExpr, Accelerate and Rayon.
- `too_late` knows only the modules in `libraries`.
- The quota is read from `/sys/fs/cgroup` as a container sees it. A quota on a slice of the host
  itself is not found. On other systems only the affinity or the number of cores counts.
- `os.environ` belongs to the whole process. Use `thread_caps` before other threads start.
- `ValueError` if `processes` or `cores` is below 1.

## Tests

`tests/concurrency/library_thread_caps` checks the shares, values set by the user, restoring after
errors and changes, late imports, a real child process, and quota files of both versions. No
library is needed.
