# Ring sampler

`measurement.ring_samples`

## Problem

A thread samples memory, queue length or temperature every second and appends to a list. After weeks
the list is the largest thing in the process, and the tool that was to find a leak is one.

## When to use it

- A long-running process should know its own recent past, without a metrics system.
- You need fine detail for the last minutes and the outline of the last days.
- Peaks matter, so an average over the hour is not enough.

## Approach

Fix the memory first. Keep the newest samples in a ring. Fold every twenty of them into one row with
lowest, highest, sum and count, and keep those rows in a second ring; fold these again for a third.

## Baseline implementation

[baseline.py](baseline.py) appends a tuple for each sample.

## Optimized implementation

[optimized.py](optimized.py):

1. Every level is a ring of typed arrays, allocated once.
2. A new sample goes to level 0 and into the open group of level 1. A full group is written to its
   ring and joins the open group of the next level.
3. Groups can be joined without loss of their lowest, highest and mean value, because sum and count
   are kept and not the mean.
4. `history` also returns the group that is still being filled, so it always reaches up to now.
5. The thread waits on an event, so `stop` does not have to wait for the interval.

## Usage

```python
import time

from velopt.measurement import RingSampler, process_memory

with RingSampler(lambda: process_memory().peak_rss, interval=0.01, capacity=100) as sampler:
    time.sleep(0.1)
print("newest samples:", len(sampler.recent()))
for row in sampler.history(1):
    print(row.count, "samples, from", row.low, "to", row.high, "mean", row.mean)
```

With one sample a second, `capacity=600`, `fold=20` and three levels: ten minutes in full detail,
more than three hours in rows of twenty seconds, and almost three days in rows of 400 seconds.

## Benchmark

```bash
velopt bench measurement.ring_samples --quick
```

Both variants store the same stream. The newest samples, and the lowest, highest and mean value of
the whole time, must be equal. `rows_kept` is what each of them holds at the end.

## Time complexity

O(1) for each sample on average, O(levels) at worst.

## Space complexity

O(capacity × levels), whatever happens. A list needs O(samples).

## Trade-offs

- Storing a sample costs more time than an append. At one sample a second nobody will notice; for
  thousands a second, add them in batches or use a histogram.
- Detail that was folded is gone. Choose `capacity` for the time in which you still ask questions.
- For a run of minutes, a list is simpler.
- If a full sample is costly, let `read` be a cheap counter at a high rate. The `high` of each row then
  is the maximum since the row before, and short peaks between costly samples are not lost.

## Limitations

- Percentiles cannot be told from folded rows. `measurement.mergeable_histogram` can do that.
- `read` runs in the sampler's thread and must be safe there. If it hangs, sampling and `stop` hang
  with it.
- A failing `read` is counted in `missed` and leaves a gap; no value is made up.
- After a long gap, a row covers more time than usual: look at the next row's `at`.
- Nothing is written to a disk. `measurement.soak_runner` does that.
- Safe for threads. `RuntimeError` when started twice, `ValueError` for impossible sizes, and
  `IndexError` for a level that does not exist.

## Tests

`tests/measurement/ring_samples` compares every level with folding a plain list, for many sizes, and
checks that memory stays fixed, that failures and missing values are counted, and that the thread
starts, samples and ends.
