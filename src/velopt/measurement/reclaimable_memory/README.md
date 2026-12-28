# Reclaimable memory

`measurement.reclaimable_memory`

## Problem

A container uses 95 % of its memory limit, day and night. An alarm goes off, the limit is doubled,
and a day later it uses 95 % again. The kernel keeps file pages as long as there is room. The one
figure mixes them with memory that can never be given back.

## When to use it

- Limits of containers or services are chosen or watched on Linux with cgroup v2.
- An alarm on "memory in use" goes off all the time, or never.
- You want to know whether a group is close to being killed or only has a warm cache.

This judges a group of processes against its limit. Take `memory_kinds` to find out what the memory
of a single process consists of.

## Approach

Read the parts and not the sum. Clean file pages and some kernel caches can be dropped at once.
Programs' own memory, shared memory, kernel structures and pages not yet written cannot. Compare the
second kind with the limit.

## Baseline implementation

[baseline.py](baseline.py) compares `memory.current` with the limit.

## Optimized implementation

[optimized.py](optimized.py), `split_group_memory` for texts and `read_group_memory` for a folder:

1. Parses `memory.stat`, and keeps all of its lines in `raw`, known or not.
2. `file` contains shared memory, so `shmem` is taken off: it is counted once, as `shared`.
3. The kernel's part comes from `kernel`, or from its single parts on older systems.
4. `droppable` is file pages without the dirty ones, plus reclaimable kernel caches. `needed` is the
   total without them.
5. What the kernel does not report is `None`, and so is everything computed from it.

## Usage

```python
from velopt.measurement import split_group_memory

# In a container: read_group_memory() reads /sys/fs/cgroup.
stat = """anon 300000000
file 650000000
shmem 150000000
kernel 20000000
sock 0
file_dirty 0
file_writeback 0
slab_reclaimable 10000000
"""
memory = split_group_memory(stat, "970000000")
print(f"in use {memory.total:,}, droppable {memory.droppable:,}, needed {memory.needed:,}")
print(f"shared {memory.shared:,}, files on disk {memory.files:,}")
```

| Figure | Can it be dropped? |
|---|---|
| `anonymous`, `shared` | only by swapping |
| `kernel`, `sockets` | no, apart from `kernel_caches` |
| `files` | yes, `unwritten` ones after they have been written |

## Benchmark

```bash
velopt bench measurement.reclaimable_memory --quick
```

Made-up groups that all show a figure near the limit, a third of them really short of memory. Both
variants must read the same totals; `false_alarms` and `missed` count wrong verdicts.

## Time complexity

O(lines of `memory.stat`), a few dozen.

## Space complexity

O(lines).

## Trade-offs

- `needed` is a lower bound for a limit, not a good limit. A group that lives from its file cache
  becomes slow long before that; see `measurement.limit_knee`.
- For a single process, `measurement.process_memory` shows what is shared and what is private.
- An alarm on failed allocations or on memory pressure says more about harm than any size does.

## Limitations

- **Linux with cgroup v2 only.** Version 1 uses other names; its figures come out as `None`.
- With swap, `anonymous` and `shared` memory can go too. How much swap a group may use is not read.
- Droppable pages in use, such as the code of running programs, are read again at once when they
  are dropped. Dropping them is possible and not free.
- `slab_reclaimable` is an upper bound: some of it is in use.
- `memory.stat` lags behind `memory.current` by a little, so `unexplained` is rarely exactly zero.
- `read_group_memory` raises `FileNotFoundError` without cgroup v2. Nothing is raised for lines that
  are not understood.
- Pure functions on text; safe for threads.

## Tests

`tests/measurement/reclaimable_memory` uses made-up files of new and old kernels, unknown and broken
lines and missing figures, and reads the real files where they exist.
