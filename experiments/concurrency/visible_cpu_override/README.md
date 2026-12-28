# A smaller visible number of processors

`concurrency.visible_cpu_override`

**An experiment, not a recommendation.** It saves threads and memory, and makes requests wait.

## Problem

Runtimes size their thread pools by the number of processors. In a small container on a large
machine many of them see the machine, not the container, and start dozens of threads for the two
processors that the container may use.

## When to use it

- The threads compute: array libraries, compression, image work. More of them than processors only
  get in each other's way.
- Memory is short, each thread is costly, and nobody waits for a burst to be over.

## Approach

Tell the runtimes a small number of processors, by the environment variable each of them reads when
it starts.

## Baseline implementation

[baseline.py](baseline.py) passes the environment on as it is, so the runtime counts by itself.

## Optimized implementation

[optimized.py](optimized.py):

1. `processor_quota()` reads how much processor time the container may use, from the control group.
2. `override_visible_cpus()` returns an environment for a child process, in which the variables of
   several families of runtimes name that number, rounded up. Variables that are set already stay.

## Usage

```python
import subprocess
import sys

from experiments.concurrency.visible_cpu_override import override_visible_cpus

program = "import os; print(os.environ['OMP_NUM_THREADS'], 'visible processors')"
subprocess.run([sys.executable, "-c", program], env=override_visible_cpus(2), check=True)
```

## Benchmark

```bash
velopt bench concurrency.visible_cpu_override --quick
```

A burst of requests that mostly wait, at a service with the thread pool Python makes by default:
once for a machine with 64 processors, once for a container with 2. Compare `peak_waiting` and
`longest_wait_ms`, not only the number of threads.

## Time complexity

O(variables), once at the start of the child.

## Space complexity

One small mapping. The child saves the threads it does not start.

## Trade-offs

**Why it is not recommended:** the pools of a service mostly hold threads that wait for a database,
a disk or another service. Their number has little to do with processors. With a pool sized for two
processors, a burst that would have been waited for side by side stands in line for a handful of
threads, and the last requests wait many times as long. The saved memory looks good on a chart,
and the waiting is seen only by those who measure it under a burst.

What helps instead: set the size of each pool where it is created, from what its threads do. For
computing threads that is the number of processors the container may use, for waiting threads the
number of calls the other side can take.

## Limitations

- It works for programs that are started with the new environment, not for the running one.
- Python itself reads `PYTHON_CPU_COUNT` from version 3.13 on; older versions ignore it.
- Newer versions of some runtimes respect the quota by themselves. A variable then takes this
  ability away.
- `processor_quota` is `None` outside of Linux and if there is no limit. It sees only the control
  group that is mounted at `root`, not a stricter one above it.
- `ValueError` for a `count` below 1. Thread-safe.

## Tests

`tests/experiments/concurrency/visible_cpu_override` checks the variables, both versions of the
quota files, a Python child where the version supports it, and that a burst gets the same answers
with fewer threads and more waiting.
