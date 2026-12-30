# Halves that went through text

`vectors.half_precision_exact`

An experiment: it works, but it is not recommended.

## Problem

A program writes vectors with six decimals, and the database stores them in half precision. Now the program
shall send halves directly. But the stored values were rounded twice, first to decimals and then to halves. Rounded
once, some come out differently, and a comparison with the old data shows changes.

## When to use it

- Only if new halves must agree bit by bit with halves that were made through text with a known number of decimals,
  for example to compare two versions of a pipeline.
- If agreement with old data is not needed, round once: `half_direct`, or `vectors.packed_transport`.

## Approach

Imitate the first rounding without making text. `round(value, 6)` finds the same decimal number as `"%.6f"` and
returns the float nearest to it, which is what reading the text gives.

## Baseline implementation

[baseline.py](baseline.py) writes the text, reads it, and packs the floats as halves.

## Optimized implementation

[optimized.py](optimized.py) has both answers:

- `half_like_text` rounds to decimals, then to halves. It gives the same bytes as the text.
- `half_direct` rounds once. It is more accurate and differs from the text for some components.

## Usage

```python
import struct

from experiments.vectors.half_precision_exact import half_direct, half_like_text

value = 0.04884342  # with six decimals: 0.048843, which is below the middle of two halves
assert struct.unpack("<e", half_like_text([value])) == (0.048828125,)
assert struct.unpack("<e", half_direct([value])) == (0.048858642578125,)
```

## Benchmark

```bash
velopt bench vectors.half_precision_exact --quick
```

The imitated text must give identical bytes. The values that are rounded once must be as close to them as the two
extra roundings allow.

## Time complexity

O(n) for all three.

## Space complexity

Two bytes for each component, and a list of rounded floats for the imitation.

## Trade-offs

- **Why it is not recommended:** `round` finds the decimal digits and converts them back, just as writing and
  reading does. The imitation saves the text but not that work, so most of the time stays, and it keeps an error
  alive that no one needs.
- Rounding once is quicker and more accurate. Accept the small differences once, and convert old data if it has to
  match.

## Limitations

- It imitates one way: fixed decimals, then the nearest half. Databases that go through single precision first
  round three times, and then the bytes can differ.
- Values beyond 65504, NaN and infinities raise `ValueError`.
- Pure functions, safe in threads. They do not wait.

## Tests

`tests/experiments/vectors/half_precision_exact` compares the bytes with the detour for random values, for values next to
ties of both roundings, for all halves and for signed zeros, and checks that rounding once is really different.
