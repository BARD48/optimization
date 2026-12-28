# Process memory that says what it does not know

`measurement.process_memory`

## Problem

"How much memory do the workers use?" is usually answered by adding up their resident memory (RSS).
A page that ten processes share is then counted ten times, so a group of forked workers seems to
hold several times what it holds. A figure that the system does not offer often ends up as 0, which
reads like good news.

## When to use it

- You need this process's resident or peak memory without installing a package.
- You add up a group of processes that share pages: forked workers, shared mappings, libraries.
- The same code runs on several systems, and you need to tell "zero" from "not reported".

## Approach

Ask the operating system, keep every figure apart, and use `None` for the ones it does not have.
Only proportional memory (PSS) may be added up over processes: it divides a shared page among the
processes that map it.

## Baseline implementation

[baseline.py](baseline.py) reads `VmRSS` of every process and adds the values up. A missing line
counts as 0.

## Optimized implementation

[optimized.py](optimized.py):

1. Linux: reads `/proc/<pid>/status` for RSS, peak and swap, and `smaps_rollup` for PSS and private
   memory. `parse_linux` does the parsing alone, so it can be tested on text.
2. Windows: asks for the working set and its peak.
3. macOS and others: only the peak is known without extra packages; `rss` is `None`.
4. `total` adds up PSS, and answers `None` if one process has none.

## Usage

```python
from velopt.measurement import process_memory, total

now = process_memory()
print("resident:", now.rss, "peak:", now.peak_rss)
print("group:", total([now]))  # None where the system does not report PSS
```

| Field | Linux | Windows | macOS |
|---|---|---|---|
| `rss` | yes | yes | `None` |
| `peak_rss` | yes | yes | yes |
| `pss`, `private` | kernel 4.14 and later | `None` | `None` |
| `swap` | yes | `None` | `None` |

## Benchmark

```bash
velopt bench measurement.process_memory --quick
```

Both variants read the same made-up `/proc` files of a worker group whose real memory is known. The
RSS of each process must be equal; `error_pct` shows how far each sum is from the truth. The time is
secondary: it only shows what the second file costs.

## Time complexity

O(processes). In a live system the kernel walks the page tables of a process to answer
`smaps_rollup`, so reading PSS costs more the more memory the process maps.

## Space complexity

O(1) for each process.

## Trade-offs

- Reading PSS is much more expensive for the kernel than reading RSS. Sample it every few seconds,
  not on every request.
- For one process that shares little, RSS says the same and is enough.
- PSS of one process changes when another one starts or ends, because the shares change.

## Limitations

- Linux keeps these counters per processor and adds them up loosely. Two readings can differ by some
  hundred KiB without any reason, and even a peak can read a little lower than before.
- `process_memory(pid)` works on Linux only (`NotImplementedError` elsewhere), and only for
  processes the caller may read. A process that has ended raises `FileNotFoundError` or
  `ProcessLookupError`.
- The peak counts from the start of the process and cannot be reset here.
- Processes are read one after another, so a group's total is not taken at one instant.
- No shared state: any thread may call it.

## Tests

`tests/measurement/process_memory` parses status texts written like the kernel's, checks that a
missing line or file becomes `None` and never 0, that a group with one unknown process has no total,
and that a live reading grows when memory is taken.
