# Sample each stratum and weigh it back

`measurement.stratified_estimate`

## Problem

Measuring a case is costly, so only a sample is measured. The expensive or failing cases are rare,
a uniform sample holds hardly any, and a hand-made mix with more of them gives a wrong overall rate.

## When to use it

- Every case can be put into a stratum cheaply, before it is measured.
- The strata differ in their rate or their cost, and some are rare.
- You want a figure for each stratum and one for the whole.

Take `measurement.nested_sample` to keep the same cases between runs of different sizes, and
`measurement.paired_interval` for a ratio of two variants measured on the same cases.

## Approach

Know the size of each stratum from the full set. Draw a fixed number from each, measure them, and
add the stratum rates weighted by their share. Give an interval from the weighted variance.

## Baseline implementation

[baseline.py](baseline.py) draws uniformly from all cases.

## Optimized implementation

[optimized.py](optimized.py): `stratified_rate(strata, measure, per_stratum=...)` with the finite
population correction. A stratum drawn completely is exact; an empty one has weight 0. The result
holds the figures of each stratum.

## Usage

```python
from velopt.measurement import stratified_rate

strata = {"short": [n % 50 == 0 for n in range(5000)], "long": [n % 3 == 0 for n in range(90)]}
result = stratified_rate(strata, bool, per_stratum=60, seed=1)
print(f"{result.rate:.3f} ({result.low:.3f} to {result.high:.3f})")
print(result.strata["long"].rate)
```

## Benchmark

```bash
velopt bench measurement.stratified_estimate --quick
```

The same number of measured cases for both; `rare_cases_measured` shows how much each learns about
the rare kind. The equality check only asks that both rates are near each other.

## Time complexity

O(sample) measurements plus O(cases) to build the strata.

## Space complexity

O(sample + strata).

## Trade-offs

- **The overall figure is not always more precise.** With the same number per stratum, a stratum
  that is most of the population gets fewer cases than a uniform sample would give it, and the
  overall interval can be wider than the uniform one. The sure gain is the figure for the rare
  stratum. For the overall rate, give large and varying strata more cases.
- A stratum chosen after looking at results is not a stratum.
- More strata need more cases in total.

## Limitations

- The measure is true or false; for amounts another variance is needed.
- The interval is a normal approximation, rough for rates near 0 or 1 with few cases.
- A case in two strata is counted twice.
- `ValueError` for no cases, `per_stratum` below 2 or a confidence outside 0 to 1.
- No shared state; safe from any thread.

## Tests

`tests/measurement/stratified_estimate` checks weights, exactness for complete strata, empty strata,
seeding, and the coverage of the interval on many seeded samples.
