# Mirrored order of runs

`measurement.mirrored_order`

## Problem

You run variant A several times, then variant B several times, and compare the means. Meanwhile the
machine warmed up, a cache filled or a neighbour started working. All of that change lands on B, and
two equal variants look different.

## When to use it

- You compare two or more variants on a machine you do not fully control.
- The runs take long enough for the machine to change between the first and the last.
- You want a ratio, and to know whether the runs agree about its direction.

## Approach

Run A B B A, again and again. A drift that grows evenly adds the same to both variants. Compare runs
that stood next to each other, and take the median of those ratios.

## Baseline implementation

[baseline.py](baseline.py) runs one variant after the other and divides the means.

## Optimized implementation

[optimized.py](optimized.py):

1. `mirrored` gives the order: each name forward, then backward, for as many rounds as you want.
2. `compare` runs each variant once for warm-up, then follows that order. A variant is a callable
   that returns its own cost, so the unit is yours: seconds, bytes, joules.
3. `Comparison.ratio` divides neighbours pair by pair and takes the median, which one disturbed pair
   cannot move.
4. `Comparison.consistent` says whether every pair points the same way.

## Usage

```python
import time

from velopt.measurement import compare


def timed(function):
    def run():
        start = time.perf_counter()
        function()
        return time.perf_counter() - start

    return run


result = compare(
    {
        "join": timed(lambda: "".join(str(n) for n in range(5_000))),
        "format": timed(lambda: "".join(f"{n}" for n in range(5_000))),
    },
    rounds=5,
)
print("format / join:", result.ratio("format"))
print("every pair agrees:", result.consistent("format"))
```

## Benchmark

```bash
velopt bench measurement.mirrored_order --quick
```

The costs are simulated, so the true ratio is known. On a steady machine both ways must find it
exactly. `error_pct` is how far each answer is from the truth when the machine slows down.

## Time complexity

O(variants × rounds) runs, twice as many as `rounds` says. The arithmetic is O(n log n) for the
median.

## Space complexity

O(variants × rounds): every cost is kept, so that the pairs can be looked at.

## Trade-offs

- Every variant must stay ready during the whole comparison. If switching between them is expensive
  (a restart, a refilled cache), blocks are cheaper, but then repeat the blocks in mirrored order.
- Variants that disturb each other (a shared cache, garbage left behind) do so more often when they
  alternate.
- With one single run each, the order cannot help.

## Limitations

- Only a drift that is about linear over neighbouring runs cancels. A sudden change hits one pair;
  the median ignores it as long as such pairs are few.
- `consistent` is a simple check of direction, not a statistical statement.
- `ValueError` for fewer than two variants or fewer than one round. An exception of a variant passes
  through and ends the comparison.
- Costs of zero make the ratios undefined (`ZeroDivisionError`).
- Runs one variant at a time in the calling thread.

## Tests

`tests/measurement/mirrored_order` checks the order itself, that a linear drift cancels where the
block order shows a difference that is not there, that one disturbed pair does not move the result,
and the errors.
