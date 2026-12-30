# Knee of a memory limit

`measurement.limit_knee`

## Problem

A service gets a memory limit. It is lowered step by step until something is killed, and set just
above that. Nothing is killed any more, and everything is slow: the kernel drops the pages of files
that are in use and reads them again and again.

## When to use it

- A memory limit for a container or service has to be chosen or defended.
- The program reads files: databases, search indexes, models, anything with a cache in the kernel.
- The same work can be run under several limits.

## Approach

Run the work under a row of limits. Compare costs per operation: pages read again after they were
dropped (refaults), time stalled for lack of memory, and swap. Above the knee they are flat. Choose
the smallest limit on the flat part.

## Baseline implementation

[baseline.py](baseline.py) takes the smallest limit under which nothing was killed.

## Optimized implementation

[optimized.py](optimized.py), the function `find_knee`:

1. Divides the counters of each `LimitSample` by its operations and takes the median per limit. A
   run without a finished operation costs infinitely much.
2. The largest limit is the measure. A limit is good if none of its costs is much higher.
3. The answer is the smallest good limit above the last bad one.
4. No answer is given for too few limits, for costs that still fall at the largest limit, and when
   all limits are alike.

## Usage

```python
from velopt.measurement import LimitSample, find_knee

mib = 1 << 20
samples = [
    # limit, operations, refaults, stalled seconds: increases during each run
    LimitSample(256 * mib, 1000, 180_000, 9.0),
    LimitSample(384 * mib, 1000, 60_000, 3.1),
    LimitSample(512 * mib, 1000, 150, 0.0),
    LimitSample(768 * mib, 1000, 90, 0.0),
    LimitSample(1024 * mib, 1000, 120, 0.0),
]
knee = find_knee(samples)
print("smallest good limit:", knee.limit // mib, "MiB")
print("too small:", knee.too_small // mib, "MiB")
```

On Linux with cgroup v2 the counters are `workingset_refault_file` and `workingset_refault_anon` in
`memory.stat`, the `total` of the `some` line in `memory.pressure` (in microseconds), and `pswpin`
and `pswpout` in pages. Read them before and after each run.

## Benchmark

```bash
velopt bench measurement.limit_knee --quick
```

Made-up programs with a known working set. For programs without cached files both ways must choose
the same limit; `limits_below_working_set` counts choices that would make a program slow.

## Time complexity

O(n log n) for n samples.

## Space complexity

O(n).

## Trade-offs

- It needs a run for every limit, each long enough to fill the caches first. The baseline needs
  fewer.
- The knee holds for this work and this data. Leave room above it for growth and for peaks.
- For programs that use only their own memory, nothing being killed is enough.

## Limitations

- **Costs are only comparable for the same work.** Give each run the same operations and a warm-up
  that is not counted.
- A page of the file cache is charged to the memory group that read it first. A later run under
  another limit can use such pages without paying for them, and looks as if it fitted. Start every
  limit with the cache cold, or bring it to the same warm state from inside its own group.
- The accepted costs are absolute, per operation, and above those at the largest limit. The defaults
  suit operations of some milliseconds; choose your own for others.
- The true knee lies between `too_small` and `limit`. Test limits in between to narrow it down.
- Only `limit` and the three costs are looked at. A program that needs processor time instead, for
  example by collecting garbage more often, needs its own check.
- `ValueError` for negative or infinite figures and for limits that are not above zero.
- A pure function on samples from any source; safe for threads.

## Tests

`tests/measurement/limit_knee` finds seeded knees through noise, for each of the three costs, and
covers killed runs, lucky runs, plateaus, too few limits and wrong samples.
