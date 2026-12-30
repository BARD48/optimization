# Fewer arenas

`memory.fewer_arenas`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

A program with many threads holds much more memory than its objects need. On Linux, glibc gives
threads heaps of their own, called arenas. What a thread has freed stays in its arena, and the other
threads cannot use it.

## When to use it

- Linux with glibc, many threads that live long, and blocks of more than some hundred bytes.
- The threads seldom allocate at the same time.
- You have measured that the process holds far more than its objects, and that a limit helps.

## Approach

Limit the number of arenas, so that threads share them. The allocator reads the limit when a program
starts, so it is put into the environment of the child.

## Baseline implementation

[baseline.py](baseline.py) passes the environment on as it is. glibc then allows eight arenas for
each processor core on 64 bit systems.

## Optimized implementation

[optimized.py](optimized.py): `arena_environment(arenas)` returns a copy of the environment with
`MALLOC_ARENA_MAX`. A limit that is there already wins, also one in `GLIBC_TUNABLES`. Where the
variable would do nothing, it raises `UnsupportedAllocator` with the reason.

## Usage

```python
import os
import subprocess
import sys

from experiments.memory.fewer_arenas import arena_environment, supported

environment = arena_environment(2) if supported() else dict(os.environ)
subprocess.run([sys.executable, "-c", "print('a child')"], env=environment, check=True)
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench memory.fewer_arenas --quick
```

Threads take turns making and freeing blocks in a child process, with the default and with one, two
and four arenas. The checksums must be equal. `retained_bytes` is the resident memory gained while
all threads are idle. Without glibc the variants with a limit are skipped.

## Time complexity

Building the environment is O(its size). In the child, threads that allocate at the same time wait
for each other when they share an arena.

## Space complexity

The free space that stays behind is that of the shared arenas, not of one arena per thread.

## Trade-offs

Why it is not recommended:

- It helps some threaded programs and slows others. Extensions that release Python's lock and
  allocate in several threads at once wait for each other.
- The benchmark is built so that the limit can help: its threads never allocate at the same time.
  When they do, their peaks add up and less is gained.
- Python's own small objects do not live in arenas of glibc, so for many programs nothing changes.
- Fewer threads, or work in smaller pieces, helps on every system and lowers the peak as well.
- For large buffers a fixed threshold (`memory.allocator_setup`) is the better tool.

## Limitations

- glibc on Linux only. `supported()` looks at the C library of this Python; a child with another one
  ignores the variable. Programs with raised privileges ignore it too.
- The limit goes on to children of the child, unless it removes the variable.
- `ValueError` for fewer than one arena.
- No state and no change to this process: safe for threads and async code.

## Tests

`tests/experiments/memory/fewer_arenas` covers limits that are there already, systems where it does
nothing, other allocators, refused values, and, on Linux with glibc, a child whose threads take
turns.
