# Conditions of a run

`measurement.run_gate`

## Problem

A figure does not say how it came about. A backup ran at the same time, somebody saved a source file
in the middle, the disk was full, the laptop slept for an hour. The result looks like any other and
ends up in the same table.

## When to use it

- Benchmarks and long tests on machines that others use too, laptops and build servers included.
- Results are collected over weeks, and somebody will ask about the odd one.
- An automatic comparison must not fail, or pass, because of the machine.

## Approach

Read the state of the machine before and after the run. The difference shows who used the
processors, whether the code changed and whether the clock was set. Mark the run as invalid with the
reasons, and list what could not be checked.

## Baseline implementation

[baseline.py](baseline.py) runs and accepts.

## Optimized implementation

[optimized.py](optimized.py):

1. `read_machine` takes one reading: steady clock, wall clock, processor time of this process and of
   the whole machine, free disk, and a digest of the files you name.
2. `RunConditions` reads at the beginning and at the end of a `with` block and compares.
3. The share of others is the machine's busy time minus this process's, over all processors.
4. A step between the two clocks shows that the wall clock was set or that the machine slept.
5. What a system does not report goes to `unknown`. It neither passes nor fails silently.

## Usage

```python
from velopt.measurement import RunConditions

with RunConditions(max_foreign_cpu=0.5, min_free_disk=100 << 20) as conditions:
    total = sum(n * n for n in range(300_000))

result = conditions.result
print("valid:", result.valid)
print("reasons:", result.reasons)
print("not checked:", result.unknown)
```

Name the sources under test with `files=[...]`, and store `result` next to the figure.

## Benchmark

```bash
velopt bench measurement.run_gate --quick
```

Made-up readings of runs, a third of them disturbed in one of four ways. Both variants must keep the
same undisturbed runs; `disturbed_runs_accepted` counts the others that got through.

## Time complexity

O(1) for each reading, plus O(bytes) for the files whose digest is taken.

## Space complexity

O(largest file) while a digest is taken.

## Trade-offs

- It judges conditions, not results. A quiet machine can still give noisy figures; see
  `measurement.noise_floor`.
- Strict limits on a shared machine reject most runs. Then the machine is the problem.
- For a single quick look at a figure this is too much.

## Limitations

- The processor time of others is known on Linux and Windows. Elsewhere it is `unknown`, as it is
  for runs shorter than a fifth of a second.
- Child processes count as others: on Unix until they have been waited for, on Windows always.
- Lower clock rates from heat or battery are not seen; repeat a known piece of work to notice them.
- In a container, the figures of the whole host are read.
- Two readings cannot show a disturbance that cancels out, such as a clock set back and forth.
- A failing block still gets its `result`, and its exception passes through. `ValueError` for
  impossible limits.
- It judges a run after its end. For a long run, also check during the run and stop early: whether the
  computer slept or changed to battery, the free disk, and disk traffic of others (the total of the
  machine less that of your processes). This class reads neither battery nor disk traffic.

## Tests

`tests/measurement/run_gate` injects readings for every reason, the limits themselves, unknown
figures and short runs, parses a Linux status text, checks the digest, and takes real readings.
