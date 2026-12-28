# Positive control

`measurement.positive_control`

## Problem

The nightly search for leaked secrets has found nothing for a year. Then somebody notices that the
log format changed eleven months ago and the pattern has not matched anything since. A search that
cannot find anything reports the same as one that finds nothing.

## When to use it

- "No findings" is reported as a success: security scans, leak checks, monitors, slow query lists.
- The probe depends on formats, rights, names or versions that change without telling it.
- A harmless case of the same kind can be created and removed.

## Approach

Plant a known case, search, remove it. If the search finds it, silence about everything else is
believable. If it does not, the run is invalid, which is neither clean nor dirty.

## Baseline implementation

[baseline.py](baseline.py) searches, and calls an empty result a success.

## Optimized implementation

[optimized.py](optimized.py), the class `ControlledProbe`:

1. `plant` creates the case and returns a token for it.
2. The unchanged probe runs over everything, the planted case included.
3. `remove` takes the case away, also when the probe raised.
4. Findings are split with `is_planted`: the planted one proves that the probe works, the others are
   the result.
5. `clean` is `True`, `False`, or `None` when the planted case was missed and nothing else was
   found.

## Usage

```python
from velopt.measurement import ControlledProbe

log = ["user 7 logged in", "password=hunter2 sent"]

probe = ControlledProbe(
    lambda: [line for line in log if "password=" in line],
    plant=lambda: log.append("password=control-7f3a") or "password=control-7f3a",
    remove=log.remove,
    is_planted=lambda line, planted: line == planted,
)
result = probe.run()
print("clean:", result.clean, "valid:", result.valid, result.findings)
```

| `clean` | Meaning |
|---|---|
| `True` | the probe works and found nothing |
| `False` | it found something real |
| `None` | it found nothing and missed the planted case as well |

## Benchmark

```bash
velopt bench measurement.positive_control --quick
```

Made-up logs, half of them with a leak, and one search in five is broken. Where the search works,
both ways must agree; `leaks_reported_as_clean` counts false good news.

## Time complexity

That of the probe, plus one plant, one remove and one comparison for each finding.

## Space complexity

O(findings).

## Trade-offs

- The planted case touches the real system for a moment. Choose one that cannot harm, and that
  other consumers of the same data will not act on.
- It proves that this kind of case is found, not every kind. Plant the hardest case that you claim
  to detect.
- If the probe is a pure function, ordinary tests with known inputs do the same without planting.

## Limitations

- **Plant through the same path as real cases.** A case that is written straight to where the probe
  looks does not test how real ones get there.
- If the process is killed during the search, the planted case stays. Give it a recognisable name.
- Without a unique token a real finding can be mistaken for the planted one.
- Errors of the probe, of `plant` and of `remove` are passed on; there is no result then.
- Holds no state between runs. Threads may share it if every planted case is a different one.

## Tests

`tests/measurement/positive_control` covers a working and a blind probe, real findings next to the
planted one, removal after errors, probes that return iterators, and several planted cases.
