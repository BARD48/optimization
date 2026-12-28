# Calibrated gate

`indexing.calibrated_gate`

## Problem

A pipeline ends with an expensive stage, for example a large model that judges candidates. It runs
for every input, also when all cheap scores already say that nothing good is among them. A threshold
would spare that work, but a guessed one either spares nothing or loses good results unnoticed.

## When to use it

- A cheap score exists before the expensive stage and is higher for useful inputs in general.
- For some hundreds of past inputs it is known whether the expensive stage was useful.
- A small, known share of misses is acceptable.

## Approach

State how many of the useful inputs may be missed. Then look at the examples: the threshold is the
highest one that keeps to this rate. Without enough examples there is no threshold, and the stage
runs as before.

## Baseline implementation

[baseline.py](baseline.py) runs the stage for every input.

## Optimized implementation

[optimized.py](optimized.py):

1. `choose_threshold` sorts the scores of the n useful examples and takes the one at place
   `miss_rate * (n + 1)`, rounded down. The "+ 1" makes room for the new input: it may land in any
   of the n + 1 gaps between the examples with equal chance.
2. The result also says how many examples it would have missed and how many useless ones it would
   have spared, so you can see whether the gate is worth having.
3. `Gate.run` calls the stage if one of the scores reaches the threshold.

## Usage

```python
from velopt.indexing import Gate, choose_threshold

past = [(0.5 + n / 200, True) for n in range(100)] + [(n / 200, False) for n in range(100)]
calibration = choose_threshold(past, miss_rate=0.05)
assert calibration.missed <= 5 and calibration.spared == 100

gate = Gate(calibration)
assert gate.run([0.1, 0.7], lambda: "costly result", otherwise="nothing") == "costly result"
assert gate.run([0.1, 0.2], lambda: "costly result", otherwise="nothing") == "nothing"
assert Gate(None).passes([0.0])  # not calibrated: always run
```

| Argument | Meaning |
|---|---|
| `miss_rate` | share of the useful inputs that may be lost, above 0 and below 1 |
| `min_useful` | without this many useful examples there is no threshold; default 50 |

## Benchmark

```bash
velopt bench indexing.calibrated_gate --quick
```

The threshold is chosen from one set of made-up inputs and used on another. The results must be the
same except for a share of misses that fits the promise. `stage_runs` and `useful_missed` are the
two sides of the trade.

## Time complexity

O(n log n) once for n examples; O(s) for each input with s scores.

## Space complexity

O(n) while the threshold is chosen, O(1) afterwards.

## Trade-offs

- **It loses results by design.** Where every useful one counts, there must be no gate.
- If the cheap score hardly tells useful from useless, the threshold is so low that nothing is
  spared. `spared` shows it.
- If most inputs are useful, there is little to spare.
- The rate is promised for the average input. A rare kind of input may be missed much more often;
  calibrate such kinds apart if they are known.

## Limitations

- The promise holds while new inputs are like the examples. After a change of the scoring, the data
  or the users, calibrate again. A score of another model needs a threshold of its own.
- Collect examples without the gate, or let a small random share of inputs pass always. Behind a
  gate, weak but useful inputs are never seen.
- The rate on one particular set of new inputs varies around the promised one.
- `None` for too few examples is a normal result and means "always run".
- `ValueError` for a rate outside (0, 1), `min_useful` below 1 and an example with NaN. A NaN in use
  passes the gate. Exceptions of the stage are passed on.
- `Gate` does not change, so threads can share it.

## Tests

`tests/indexing/calibrated_gate` compares the threshold with a search over all possible ones, checks
the miss rate on held-out data over many seeded sets, ties, too few examples, NaN, and that the
stage is not called below the threshold.
