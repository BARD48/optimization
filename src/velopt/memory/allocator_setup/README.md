# Allocator setup for a child process

`memory.allocator_setup`

## Problem

A service reads a few large files, frees them, and its process stays large. On Linux with glibc a
large buffer at first gets a mapping of its own, which goes back to the system when it is freed. But
glibc adapts: once such a buffer was freed, it serves buffers up to that size from the heap. There a
freed one can only be returned if nothing alive lies behind it.

## When to use it

- Linux with glibc, a long-lived process, and buffers of some hundred kilobytes or more that come
  and go between small ones that stay.
- You start the process yourself, so you can set its environment.
- You have seen that resident memory stays high although the objects are gone.

## Approach

Set the threshold for separately mapped buffers to a fixed value. That also ends the adapting. The
allocator reads the setting when a program starts, so it is put into the child's environment.

## Baseline implementation

[baseline.py](baseline.py) passes the environment on as it is.

## Optimized implementation

[optimized.py](optimized.py):

- `allocator_environment(threshold)` returns a copy of the environment with
  `MALLOC_MMAP_THRESHOLD_` and `MALLOC_TRIM_THRESHOLD_` (the trailing underscore belongs to the
  names).
- A setting that is there already wins, also one in `GLIBC_TUNABLES`.
- Where the variables would do nothing, it raises `UnsupportedAllocator` with the reason: another
  system, another C library, or another allocator in `LD_PRELOAD`.
- `supported()` answers the same question without an error.

## Usage

```python
import os
import subprocess
import sys

from velopt.memory import allocator_environment, supported

environment = allocator_environment(256 * 1024) if supported() else dict(os.environ)
subprocess.run([sys.executable, "-c", "print('a child')"], env=environment, check=True)
```

| Argument | Meaning |
|---|---|
| `threshold` | from this size on, buffers are mapped apart; 4096 bytes to 32 MiB |
| `trim` | free bytes that may stay at the end of the heap; default: `threshold` |
| `environment` | what to start from; default: that of this process |

For a service that you do not start from Python, set the two variables in its unit or container.

## Benchmark

```bash
velopt bench memory.allocator_setup --quick
```

A child makes and frees large buffers, with small ones that stay in between, once with the
environment as it is and once with fixed thresholds. The checksums must be equal. `retained_bytes`
is the resident memory it has gained at the end. Without glibc the second variant is skipped.

## Time complexity

Building the environment is O(its size). In the child, each buffer above the threshold costs two
system calls, and its pages are filled with zeros again each time.

## Space complexity

After freeing, the process holds the living buffers plus up to `trim` bytes at the end of the heap,
instead of up to its earlier peak. The peak itself does not change.

## Trade-offs

- Programs that make and free large buffers all the time become slower, because mapping and first
  use of each page cost time. That is why glibc adapts. A higher threshold is the middle way.
- It does not help with small objects. Python keeps those in areas of its own.
- If memory stays high because of many threads, look at the number of arenas instead.
- Work in smaller pieces, if you can: that lowers the peak too, on every system.

## Limitations

- glibc on Linux only. `supported()` looks at the C library of this Python; a child with another one,
  or a statically linked one, ignores the settings.
- The settings go to all children of the child as well, unless it removes them. Programs with raised
  privileges ignore them.
- The number of separate mappings is limited by the system; glibc falls back to the heap beyond it.
- `ValueError` for a threshold that glibc would ignore, and for a negative `trim`.
- No state and no change to this process: safe for threads and async code.

## Tests

`tests/memory/allocator_setup` covers settings that are there already, systems and libraries where it
does nothing, other allocators, refused values, and, on Linux with glibc, that a child really returns
the buffers and gives the same result.
