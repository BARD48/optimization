# Keep the interpreter lock across tiny calls

`native.kept_lock`

## Problem

A foreign function binding gives the interpreter's global lock up around every call. That is
right for calls that take long. For a call of some nanoseconds in a loop, releasing and taking the
lock costs more than the call. While another thread wants the lock it is far worse: after each
call the caller waits in line to get it back.

## When to use it

- A trivial function (a character class, a small conversion, a field of a handle) is called many
  times from Python.
- The program has other threads that are busy in Python, or the loop is hot.
- The function never blocks, and you know this from its documentation or source.

## Approach

Bind those few functions with the calling convention that keeps the lock, `ctypes.PyDLL` instead
of `ctypes.CDLL`, and leave everything else as it is.

## Baseline implementation

[baseline.py](baseline.py) binds through the library as usual. Every call releases the lock.

## Optimized implementation

[optimized.py](optimized.py) makes a `PyDLL` over the handle of the library that is loaded
already, with the same `use_errno` and `use_last_error` settings, and binds the named functions
from it. The original bindings are untouched. Functions that take a callback are refused.

## Usage

```python
import ctypes
import sys

from velopt.native import keep_lock

library = ctypes.CDLL("ucrtbase" if sys.platform == "win32" else None)
tiny = keep_lock(library, {"abs": ([ctypes.c_int], ctypes.c_int)})
distance = tiny["abs"]
print(distance(-3))  # 3
```

## Benchmark

```bash
velopt bench native.kept_lock --quick
```

`abs` in a loop, alone and beside a thread that counts in Python. The sums must be equal.
`other_thread_steps` shows how far the other thread came. The data set `blocking` sleeps inside
one call: there the kept lock stops the other thread for the whole time and saves nothing.

## Time complexity

O(calls) for both. The difference is the constant of one release and one reacquisition per call,
and the waiting for the lock when others want it.

## Space complexity

O(number of bound functions).

## Trade-offs

- While the loop runs beside a busy thread, the other thread gets less of the lock: it no longer
  gets it at every call, only when the switching interval ends.
- One call for a whole batch removes the calls themselves (`native.coarse_call`). Prefer that where
  such a function exists or can be written.
- To see whether a given call releases the lock, try it (`measurement.lock_release_probe`).
- A call that takes long belongs on the usual binding, and from an event loop into a thread
  (`concurrency.off_loop`).

## Limitations

- **A wrong choice stops the whole process.** A function that sleeps, reads, waits for a lock or
  calls back into Python must not be listed. If it waits for something that needs a Python thread,
  the program hangs. Only callback argument types can be recognised.
- A library that is not safe for threads keeps its own lock. The interpreter's lock may hide the
  need today and not tomorrow.
- A free-threaded build of Python has no global lock. The binding still works and gives nothing to
  keep.
- `errcheck` of an existing binding is not copied: set it on the returned function.
- 32 bit Windows: `stdcall` libraries are refused.
- Uses the private attributes `_FuncPtr`, `_name` and `_handle` of a loaded library.

## Tests

`tests/native/kept_lock` compares results, `errno` and argument errors of both bindings, checks
that the original bindings are unchanged, that a pending Python exception is raised, that
callbacks and unknown names are refused, and shows with a sleeping call that another thread runs
under the usual binding and stands still under this one.
