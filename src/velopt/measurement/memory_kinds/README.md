# Resident memory by kind

`measurement.memory_kinds`

## Problem

The resident memory of a process keeps growing, and somebody opens a ticket about a leak. Often
nothing leaks: the process reads a large file through a mapping, and the system counts every page
it has touched as resident. It gives those pages back as soon as memory is short. One number
cannot tell the two apart. It also misses a real leak whose old pages were swapped out.

## When to use it

- Resident memory grows and you have to decide whether to look for a leak.
- The process maps files: databases, search indexes, models, numeric arrays on disk.
- Workers share memory, and each of them seems to hold all of it.

This looks at a single process. Take `reclaimable_memory` for a container or service that has a
memory limit.

## Approach

The kernel knows for each page whether it has a file behind it, belongs to shared memory, or is
private. Ask for the sums by kind and compare the kinds, not the total. Only private memory that
grows without end is a leak. What a system does not report is `None`.

## Baseline implementation

[baseline.py](baseline.py) reads `VmRSS` and raises an alarm when it has grown.

## Optimized implementation

[optimized.py](optimized.py):

1. On Linux it reads `/proc/<pid>/smaps_rollup`: `Pss_Anon` is `heap`, `Pss_File` is
   `mapped_files`, `Pss_Shmem` is `shared` and `SwapPss` is `swapped`. A page used by several
   processes is divided among them, and `basis` is `"proportional"`.
2. Without that file, or when an older kernel does not split it, the `Rss...` lines of `status`
   are used. They count shared pages in full, and `basis` is `"resident"`.
3. `total` is the sum of the three parts. Where parts are unknown, it is what the system calls
   resident, and `rest` is the share that nothing explains.
4. `growth_since` compares two readings kind by kind. It refuses readings with a different basis.

| | total | heap | mapped files | shared | swapped |
| --- | --- | --- | --- | --- | --- |
| Linux | yes | yes | yes | yes | yes |
| Windows | yes | recent versions | `None` | `None` | `None` |
| macOS | yes | yes | yes | `None` | compressed |

## Usage

```python
from velopt.measurement import memory_kinds

before = memory_kinds()
rows = [bytes(1000) for _ in range(20_000)]
growth = memory_kinds().growth_since(before)

for kind, gained in growth.items():
    print(kind, "unknown" if gained is None else f"{gained / 2**20:+.1f} MiB")
```

`parse_memory_kinds(status, smaps_rollup)` does the same with texts you have collected elsewhere.

## Benchmark

```bash
velopt bench measurement.memory_kinds --quick
```

Made-up processes map files, share memory, stay as they are, leak, or leak into swap.
`false_alarms` counts growth that is no leak but was called one, `missed` leaks that were not seen.

## Time complexity

O(1) for the reader. The kernel walks all pages of the process to answer `smaps_rollup`, so one
reading is O(resident pages) there. `status` and the calls of the other systems are O(1).

## Space complexity

O(1).

## Trade-offs

- A reading takes longer than one of `VmRSS`, and the kernel holds a lock on the address space
  meanwhile. Read every few seconds or minutes, not for every request.
- [process_memory](../process_memory/README.md) is the one to use when only the size of a group of
  processes matters. It does not say what the memory consists of.
- A growing `heap` says that private memory grows, not who holds it. Continue with
  [live_objects](../live_objects/README.md) or
  [allocation_profile](../allocation_profile/README.md).

## Limitations

- `heap` is private memory without a file, not only what `malloc` returned: thread stacks and the
  changed pages of private file mappings are in it. Memory that the program freed but its allocator
  kept is in it too, so a `heap` that rose once and then stays is no leak.
- Files on a memory file system such as `/dev/shm` are `shared`, not `mapped_files`.
- `swapped` on Linux leaves out swapped pages of shared memory. On macOS it is what the system has
  compressed, in memory or on disk.
- Files read with ordinary `read` calls are in the page cache of the system, not in the process.
  A memory limit of a container counts them anyway; see
  [reclaimable_memory](../reclaimable_memory/README.md).
- With the proportional basis, a figure grows when another process that shared the pages ends.
- Another process can only be read on Linux, and only with the right to do so. For a foreign user
  the basis falls back to `"resident"`. `OSError` when the process does not exist.

## Tests

`tests/measurement/memory_kinds` parses made-up texts of new and old kernels, of kernel threads and
with broken lines, checks that the sums agree and that unknown never becomes zero, and measures a
real allocation. The test with a real mapped file runs on Linux only.
