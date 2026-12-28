# How Velopt measures

```bash
velopt bench caching.ttl_cache --quick       # smallest data set, a few seconds
velopt bench caching.ttl_cache               # every data set
velopt bench caching.ttl_cache --isolate     # adds peak memory of fresh processes
velopt bench --all --quick                   # every technique that needs no server
python benchmarks/runner/run_all.py --output benchmarks/results/local   # the long run, resumable
```

## Order of events

1. The data set is made by code from a fixed seed.
2. Every variant runs once, and its result is compared with the reference's. If one differs, the
   run ends there: a wrong answer has no speed.
3. A warm-up decides how many calls make one sample, long enough for the clock.
4. Samples are taken in mirrored order, A B B A, so that a machine that slowly gets hotter or busier
   treats both variants alike.
5. Memory is measured in runs of its own, because measuring it slows the code down.

## What the columns mean

| Column | Meaning | When it is missing |
|---|---|---|
| wall | median elapsed time of one call | never |
| vs ref | wall divided by the reference's; below 1 is faster | |
| cpu | processor time of all threads, per call | too close to the step of the system's CPU clock |
| python peak | highest memory Python allocated during one run (`tracemalloc`) | with `--no-memory` |
| process peak | peak resident memory of a fresh process, minus the same process without the run | without `--isolate`, or where the system cannot tell |
| observed | facts read from the result: bytes written, calls made, longest queue | if the technique has none |

`n/a` means "not measured". It is never written as zero.

`python peak` does not see memory that C libraries take on their own; `process peak` does, but it
includes what the allocator keeps. Read both before you conclude anything about memory.

## Reading the result

- The figures belong to one machine, one Python version and synthetic data. Compare variants of one
  run, not runs of different machines.
- These are small, isolated operations. A step that becomes twice as fast changes a program only by
  the share that step had. Do not add up percentages of different techniques.
- For many techniques time is not the point. They keep memory flat, protect a pool or avoid a second
  request, and may cost a little time. Their benchmarks report the fact that matters under
  `observed`.
- A variant that is slower stays in the table.

## Writing a suite

```python
from velopt.bench import Suite, Variant, run_suite

suite = Suite(
    technique="memory.example",
    variants=[
        Variant("list", lambda n: sum([x * x for x in range(n)])),
        Variant("generator", lambda n: sum(x * x for x in range(n))),
    ],
    datasets={"small": lambda: 1_000, "large": lambda: 100_000},
)
report = run_suite(suite, sizes=["small"], rounds=2, sample_seconds=0.001)
assert report.of("generator", "small").wall_median_s > 0
```

`setup` and `teardown` of a variant are not timed. `equivalent` replaces `==` where a tolerance or a
decoded comparison is needed. `observe` turns a result into facts for the last column.
