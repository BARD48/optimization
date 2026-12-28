# Cheap bound for a costly unit

`serialization.cheap_unit_bound`

## Problem

A limit is defined in a unit that is costly to count, such as the tokens of a particular counter.
Every item is counted exactly, although most are nowhere near the limit.

## When to use it

- Many items are checked against one limit, and most are far below or far above it.
- You can sample inputs of each kind (language, format) to measure the units per byte.

When the other side is the one that refuses, see `io` retry techniques instead; to guess the cost
of a job for choosing a lane use `concurrency.cost_estimate`, which predicts and never refuses.

## Approach

Keep, per kind of input, the worst units per byte seen. Accept an item that fits even at that
ratio plus a margin, refuse one that exceeds the limit even at the best ratio, and count only what
lies between. A kind that was never measured is always counted.

## Baseline implementation

[baseline.py](baseline.py), `ExactLimit`, counts everything.

## Optimized implementation

[optimized.py](optimized.py), `CheapBound`: `calibrate` learns the ratios, `check` answers,
`audit` counts an item anyway and tightens the bound if it was worse than anything seen. Every
exact count near the edge also teaches it.

## Usage

```python
from velopt.serialization import CheapBound

bound = CheapBound(100, count=lambda text: len(text.split()))
bound.calibrate("prose", ["plain words of the usual length", "and a few more of them"])
print(bound.check("short text", "prose"))
print(bound.check("short text", "unknown kind").counted)
```

Run the example with `velopt demo serialization.cheap_unit_bound`.

## Benchmark

```bash
velopt bench serialization.cheap_unit_bound --quick
```

Items of mixed length against one limit, with a made-up tokenizer. The verdicts must be equal.
Look at `exact_counts` and the time.

## Time complexity

O(1) for ASCII text settled by the bound (O(n) to see that it is ASCII, far cheaper than
counting); otherwise the cost of encoding, and of counting near the edge.

## Space complexity

O(number of kinds).

## Trade-offs

- With a counter that is nearly free, or items mostly near the limit, it only adds work.
- A kind with very uneven ratios gives a wide band that is counted anyway.
- One odd sample makes the bound cautious for good.

## Limitations

- The guarantee is empirical: an input denser than the worst seen plus the margin is accepted
  although it does not fit. Where that must never happen and a proven ratio exists, use it as the
  only sample and set `margin=0`.
- A refusal without counting can likewise be wrong for unusually compressible input, such as one
  character repeated.
- `ValueError` for negative settings and empty calibration, `KeyError` for auditing an unknown
  kind. Thread-safe if `count` is.

## Tests

`tests/serialization/cheap_unit_bound` compares with exact counting on seeded and edge inputs, and
covers unknown kinds, margin, overhead and tightening by audits.
