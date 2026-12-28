# Peak memory of one job

`measurement.job_peak`

## Problem

A worker process runs one job after another, and you want to know how much memory each of them
needs. The system keeps a high-water mark, but only one for the whole life of the process. After
one large job, every later job seems to need as much as that one.

## When to use it

- Jobs run one at a time in a process that stays: a queue worker, a batch run, a test session.
- The peak decides something: how many workers fit, which jobs need a larger machine.
- Memory outside Python counts too: images, arrays, compiled libraries.

## Approach

Put the mark back to the present level before each job, and read it afterwards. Linux allows that.
Where it is not possible, use what the mark still proves: if it rose during a job, its new value
is that job's peak. If it did not rise, the job's peak is unknown, and only an upper limit is.

## Baseline implementation

[baseline.py](baseline.py) reads the process maximum when the job is done.

## Optimized implementation

[optimized.py](optimized.py):

1. `JobPeak` takes a lock for the whole process. A second job at the same time is refused, because
   there is only one mark.
2. On Linux it writes `5` to `/proc/self/clear_refs`, which sets `VmHWM` to the resident memory.
3. It reads the mark once more and checks that it did fall. Some sandboxes accept the request and
   do nothing.
4. After the job, `peak` is the mark. Without a reset it is the mark only if that rose, and `None`
   otherwise. `at_most` is always the mark.

## Usage

```python
from velopt.measurement import JobPeak

with JobPeak() as job:
    data = b"x" * 50_000_000

if job.peak is None:
    print("unknown, at most", job.at_most)
else:
    print("peak", job.peak, "before", job.before, "growth", job.growth)
```

`JobPeak(source)` takes the figures from another object with `reset()` and `read()`, for tests.

## Benchmark

```bash
velopt bench measurement.job_peak --quick
```

A simulated process runs small jobs and a few large ones whose peaks are known. `wrong` counts jobs
with a peak that is not theirs, `unknown` those without one. The last variant is a system on which
the mark cannot be reset.

## Time complexity

O(1) for each job: one small write and two small reads.

## Space complexity

O(1).

## Trade-offs

- For jobs of less than a millisecond, reading `/proc` can cost more than the job.
- The mark is that of the process. After a reset, other tools in this process that read the maximum
  see the lowered one. Read it before, if you need both.
- On Windows and macOS most small jobs after a large one stay unknown. **Fallback:** run the job in
  a process of its own with [fresh_process_run](../fresh_process_run/README.md); then every peak is
  known, on every system. Do that too when jobs overlap.
- If only Python objects matter, `tracemalloc` can reset its own peak on every system, but it slows
  the job down.

## Limitations

- Resident memory of the whole process: what other threads allocate meanwhile is counted, and memory
  kept from earlier jobs is part of `before` and of `peak`. `growth` is the difference.
- Memory that an earlier job freed but the allocator kept is resident already. A job that reuses
  it shows less growth than it would on its own.
- Linux counts resident pages with a small delay, so differences below a few hundred KiB mean little.
- `JobPeakBusy` (a `RuntimeError`) for a job inside or beside another one. The exception of a job
  passes through, and its peak is still set.
- A figure that cannot be read is `None`, never zero.

## Tests

`tests/measurement/job_peak` parses made-up `status` texts, replays jobs in a simulated process with
and without reset, checks a reset that is accepted and ignored, overlapping jobs, threads and
errors, and measures a real allocation in a fresh process.
