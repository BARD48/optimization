# Who holds the memory after a load

`measurement.retained_memory`

## Problem

After a load test the process holds three times the memory it had before, and it stays that way.
Somebody opens a ticket "memory leak" and searches the code for days. Often there is none: the
objects are gone, and the allocator keeps their room because one small block still sits at the end
of it. In another process that does leak connections, resident memory hardly moves, and nobody
looks.

## When to use it

- Resident memory does not go back after a load, and you must decide whether that is a bug.
- A soak test needs a verdict that names the owner, not only a curve.
- Before you change the allocator or its settings: see whether it is the owner at all.

## Approach

Look at the process three times: before the load, under it, and when it is idle again. Read the
memory by owner each time, and compare the owners.

## Baseline implementation

[baseline.py](baseline.py) compares resident memory before and after. Every rise is a leak.

## Optimized implementation

[optimized.py](optimized.py). `memory_anatomy` runs the garbage collector and then reads:

| Part | Where it comes from |
|---|---|
| `resident` | `/proc/self/statm`, or the working set on Windows |
| `live_python` | sizes of the objects the collector knows and of the plain ones in their containers |
| `blocks` | `sys.getallocatedblocks()`: everything that Python's allocator has given out |
| `allocator_used`, `allocator_free` | `mallinfo2` of glibc 2.33 or later |
| `garbage` | objects in cycles that waited for the collector |
| `tasks`, `threads` | asyncio and `threading` |
| `handles` | `/proc/self/fd`, `/dev/fd`, or the handle count of Windows |

What a system does not offer is `None`, never 0. `explain_retained` takes the three readings and
gives the first verdict that applies: `handles grew`, `live objects grew` (tasks, threads and memory
in use by C code count as such), `settled`, `retained by the allocator`, or `unknown`.

Reading the objects of a running program can end the process: some are still being made by C code,
and others show things that have ended already. `live_python` therefore

1. never follows references with `gc.get_referents`, and calls no method of the program's classes;
2. reads the contents of exact dicts, lists, tuples and sets only, and of these only strings, bytes,
   byte arrays, numbers and further tuples and dicts;
3. checks that every place of a list or tuple is filled before it reads one;
4. keeps no reference to a tuple that another thread may still be filling.

## Usage

```python
from velopt.measurement import explain_retained, memory_anatomy

cold = memory_anatomy()
results = [bytes(100_000) for _ in range(300)]  # the load
loaded = memory_anatomy()
del results[100:]  # a third is forgotten
idle = memory_anatomy()

verdict = explain_retained(cold, loaded, idle, tolerance=2_000_000)
print(verdict.kind)
print(verdict.reason)
```

Run the load twice and take `cold` after the first round. Then imports, pools and caches that fill
once are not taken for growth.

| Argument of `explain_retained` | Meaning |
|---|---|
| `tolerance` | bytes of growth that do not count |
| `more` | additional handles, threads or tasks that do not count |

## Benchmark

```bash
velopt bench measurement.retained_memory --quick
```

Made-up readings of processes whose owner is known. Both variants must agree where resident memory
is enough to decide; `leaks_missed` and `false_alarms` count the wrong answers for the others.

## Time complexity

O(n) for n live objects in `memory_anatomy`; O(1) for the verdict.

## Space complexity

`memory_anatomy` needs, while it runs, a list of all objects for a moment, then one of the
containers and a set of what it has counted.

## Trade-offs

- A reading takes as long as the walk over all objects, and holds up other threads in parts of it.
  Take it outside of timed runs, and in a service only on request.
- Resident memory alone is cheap enough to be watched all the time. Watch it, and use this when it
  stays high.
- The verdict names the owner, not the line of code. Continue with `measurement.allocation_profile`
  for objects. `measurement.memory_kinds` splits the same memory by kind of mapping instead.

## Limitations

- **`live_python` is a lower bound.** It leaves out what sits only in attributes of instances, in
  `__slots__`, in subclasses such as named tuples, in deques, and in frames of functions: a dict of
  plain values that only a local variable holds is not seen. A leak there shows in `blocks`, which counts pieces and not bytes, and on glibc in `allocator_used`.
- Memory of C extensions is not a Python object. It shows only in `allocator_used`, and only if the
  extension uses `malloc`.
- Compare readings of one process, not of different versions of Python: sizes and the way attributes
  are stored differ.
- Python's own allocator for small objects keeps memory as well, and offers no figure for it. That
  ends in `unknown`.
- `allocator_free` counts free space even if its pages have been returned to the system. The verdict
  asks for a growth of resident memory first, so this does not mislead it.
- Outside glibc, for example on Windows, macOS and Alpine, a high resident memory without other
  growth is `unknown`. On macOS resident memory is not read either.
- CPython only. In a build without the global lock, call it while no other thread is making tuples.
- Reading takes memory itself, which can remain in the allocator. Expect some MiB of it. Containers
  that the program drops meanwhile end a little later, in the thread that reads.
- Tasks are counted for one event loop. Call it inside the loop, or pass the loop.
- An object can be alive on purpose, like a cache that has filled. That is for you to judge.

## Tests

`tests/measurement/retained_memory` checks every verdict with made-up readings, parts that are
missing, real planted leaks of objects, handles, tasks and threads, and, where glibc is present,
real memory that only the allocator retains. In processes of their own it reads while containers are
being filled and while other threads make and drop tuples, dates, dicts, generators and exceptions.
