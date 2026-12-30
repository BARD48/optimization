# Noise floor

`measurement.noise_floor`

## Problem

Two runs of the same code never take the same time. A comparison therefore always finds a
difference, and small ones are reported as gains. Some later vanish, and some were losses.

## When to use it

- You are about to report a difference of a few percent.
- A pipeline should fail on "slower", without failing at random.
- You do not know how quiet this machine is today.

## Approach

Compare the reference with itself first, in the same way and with as many runs as in the real
comparison. What that comparison yields is noise by definition. A difference that is not larger is
no difference.

## Baseline implementation

[baseline.py](baseline.py) divides the means of both variants and reports whatever differs by more
than one percent.

## Optimized implementation

[optimized.py](optimized.py):

1. Runs pairs of neighbours and divides their costs. The order inside a pair changes every time.
2. In the pairs of the reference with itself the sides are exchangeable. Pairs are drawn again
   hundreds of times with random sides, and the median of each draw shows how far medians stray.
3. The floor is the distance that 95 % of these medians keep.
4. The same number of pairs of reference and candidate gives one median ratio. Inside the floor it
   is called `no difference`.

## Usage

```python
import time

from velopt.measurement import against_noise


def cost_of(function):
    def run():
        start = time.perf_counter()
        for _ in range(20):
            function()
        return time.perf_counter() - start

    return run


numbers = list(range(1_000))
result = against_noise(
    cost_of(lambda: sorted(numbers)), cost_of(lambda: sorted(numbers, reverse=True)), pairs=10
)
print(result.verdict, "- ratio", result.ratio, "floor", result.floor)
```

`noise_floor(cost)` gives the floor alone, for comparisons you run yourself.

## Benchmark

```bash
velopt bench measurement.noise_floor --quick
```

The costs are simulated, so the true ratio is known: equal, a fifth cheaper, or twice as expensive.
Both variants must recognise the last one. `false_claims` counts equal variants that were called
different, `missed` the savings that were not found.

## Time complexity

4 × `pairs` runs of the variants, half of them for the floor, and a fixed number of draws of `pairs`
values.

## Space complexity

O(pairs).

## Trade-offs

- It doubles the number of runs. For runs of many minutes, measure the floor once a day and reuse
  it, as long as the machine and the load stay the same.
- It protects against false claims, not against missed ones: a small real gain on a noisy machine is
  reported as no difference. More pairs lower the floor.
- For a difference of several times, two runs are enough.

## Limitations

- At 95 % one comparison of equal variants in twenty would still be called different. The floor is
  an estimate itself, so in practice it happens a little more often than that.
- A machine that becomes noisier between the two halves makes the floor too low.
- An error that is the same for every run of a variant, such as an unlucky memory layout, is not
  noise and is not found. Repeat the comparison in new processes.
- `ValueError` for fewer than six pairs, a cost that is not positive, or a confidence outside of 0
  to 1. Exceptions of a variant pass through.

## Tests

`tests/measurement/noise_floor` uses simulated costs with known noise: false claims stay near the
promised share, real differences are found, the floor falls with more pairs, a constant cost has no
noise, a bias towards the second run cancels, and wrong arguments are refused.
