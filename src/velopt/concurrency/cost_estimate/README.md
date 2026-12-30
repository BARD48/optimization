# Cost estimate from the real driver

`concurrency.cost_estimate`

## Problem

Jobs go to a light or a heavy lane by the size of their input, because the size is at hand. But a
small file can hold a drawing of enormous dimensions or an archive that unpacks to a thousand times
its size, while a large file may be a photograph that is copied and nothing more. The size sends
the first into the light lane, where it blocks everybody, and the second into the heavy one, where
it waits for nothing.

## When to use it

- A job must be sorted by weight before it starts, for a lane, an order or a limit.
- What really makes it expensive can be read cheaply: a header, a directory, a row count.
- The jobs' real cost is known afterwards, at least roughly.

## Approach

Name the drivers of the cost and give each a weight. Compare the weighted sum with a threshold.
After the job, compare the guess with the outcome and move a common factor a little, within fixed
limits. The guess decides where a job waits and never whether its result is right.

## Baseline implementation

[baseline.py](baseline.py): heavy means "more bytes than the threshold".

## Optimized implementation

[optimized.py](optimized.py):

- `estimate(drivers)` returns the cost, whether it is heavy, and the share of each driver.
  `explain()` puts that into one line for a log.
- `learn(estimate, actual)` moves the correction towards `actual / guess` on a log scale. One
  outcome moves it by at most the share `rate`, and it stays between `1 / max_correction` and
  `max_correction`.
- Weights cannot be negative, so the estimate grows with every driver, whatever was learned.

## Usage

```python
from velopt.concurrency import CostModel

model = CostModel({"pixels": 1e-8, "pages": 0.01}, base=0.005, threshold=0.5)  # in seconds
estimate = model.estimate({"pixels": 80_000_000, "pages": 2})
print(estimate.explain())
assert estimate.heavy
model.learn(estimate, actual=0.9)  # it took 0.9 seconds
```

Where to find drivers: width and height in the first bytes of a PNG, `file_size` of each entry in
`zipfile.ZipFile.infolist()`, the dimensions of a sheet, the row count a database plans with. Run
the example with `velopt demo concurrency.cost_estimate`.

## Benchmark

```bash
velopt bench concurrency.cost_estimate --quick
```

Archives with noise, text and zeros are judged and unpacked. Checksums are compared. `misjudged`
counts jobs that would have gone to the wrong lane. The third variant starts with a wrong weight
and has only its outcomes to correct it.

## Time complexity

O(number of drivers) for an estimate, O(1) for an outcome, plus whatever reading the drivers takes.

## Space complexity

O(number of drivers). One number is kept from all outcomes.

## Trade-offs

- If the cost does follow the size, as for hashing or copying, the size is the right driver, and
  this model with the single driver `bytes` is only a longer way to write it.
- Reading a driver is extra work for each job. It must stay far below the cost of the job.
- One correction covers all inputs. If tables turn out slower than guessed and images faster, use a
  model for each kind, or they pull the common factor back and forth.
- A larger `rate` follows changes faster and jumps more.

## Limitations

- For a sparse grid, such as a sheet with a few cells far apart, the driver is the number of
  stored cells, not the rows times columns of the rectangle around them.
- Drivers come from the input and may lie: a file can declare any size. Never use the estimate as
  a safety limit; enforce limits while working, for example by raising `TooHeavy` in `TwoLanes`.
- Errors beyond `max_correction` are not corrected. They mean that a weight is wrong or that a
  driver is missing.
- Unknown drivers, negative amounts, infinity and NaN are a `ValueError`.
- Safe to use from threads. The correction is not stored: it starts at 1 in every process.

## Tests

`tests/concurrency/cost_estimate` checks the sum and the threshold, that more input never looks
cheaper, that the correction follows outcomes and stays in its limits with wild ones, that wrong
guesses change the lane but not the results, the explanation, use from threads, and refused input.
