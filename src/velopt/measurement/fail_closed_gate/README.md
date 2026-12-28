# Gate that fails closed

`measurement.fail_closed_gate`

## Problem

The build compares the new version with the old one and turns red if something is worse. The new
version crashes before it writes its results. Nothing is worse, so the build is green. The same
happens with a renamed metric, two pairs instead of two hundred, and `nan`, which is never greater
than any limit.

## When to use it

- A script decides without a person whether a change may go on.
- The figures come from another program, a file or a service, any of which can fail quietly.

## Approach

Ask whether the comparison took place before asking what it says. "Pass" needs every metric with a
limit, on both sides, with enough complete pairs. Everything else that is not clearly worse is
"undecided", which is not a pass and has its own exit code.

## Baseline implementation

[baseline.py](baseline.py) returns 1 if a metric is beyond its limit and 0 otherwise.

## Optimized implementation

[optimized.py](optimized.py), the function `decide`:

1. Collects gaps: no figures, no limits, a missing metric, lists of different length, incomplete
   pairs, too few pairs.
2. Compares the median of the pairs' ratios with the limit, for each metric without a gap.
3. Something worse gives `fail`, also beside gaps. Otherwise any gap gives `undecided`.
4. All reasons are listed, not only the first.

## Usage

```python
from velopt.measurement import MetricLimit, decide

limits = {"latency": MetricLimit(most=1.05), "recall": MetricLimit(least=0.98)}
reference = {"latency": [10.0, 11.0, 10.5, 12.0, 10.0], "recall": [0.91, 0.90, 0.92, 0.90, 0.93]}
candidate = {"latency": [9.0, 10.0, 9.5, 11.0, 9.0]}

decision = decide(reference, candidate, limits)
print(decision.verdict, decision.reasons)
print("exit code:", decision.exit_code)  # hand it to sys.exit() in a script
```

| Verdict | Exit code | Meaning |
|---|---|---|
| `pass` | 0 | everything was compared and is within its limits |
| `fail` | 1 | something is beyond its limit |
| `undecided` | 3 | the comparison did not take place, or only in part |

## Benchmark

```bash
velopt bench measurement.fail_closed_gate --quick
```

Made-up results, a third of them incomplete in one of six ways. Complete ones must get the same exit
code from both gates; `passed_without_proof` counts green builds without a comparison.

## Time complexity

O(n log n) for n pairs of each metric.

## Space complexity

O(n).

## Trade-offs

- Builds stop when the measurement breaks. That is the point, but somebody has to look after it.
- One incomplete pair is enough for `undecided`. If gaps are normal, leave out the pairs yourself,
  on both sides, and write down how many.
- The verdict takes the median at face value. For figures with noise, get the limit from the noise:
  see `measurement.live_reference_gate`.

## Limitations

- Figures must be finite and not negative. Two zeros count as equal, and anything above a zero is
  infinitely more.
- Metrics without a limit are ignored, also when they are missing.
- `ValueError` for a `MetricLimit` without a usable ratio and for `min_pairs` below 1. Bad figures
  never raise; they are gaps.
- A crash of the gate itself must also stop the build: do not catch it and go on.
- A pure function; safe for threads.

## Tests

`tests/measurement/fail_closed_gate` tries every way to be incomplete, checks that no spoiled input
from a seeded generator ever passes, and covers both directions, zeros and exit codes.
