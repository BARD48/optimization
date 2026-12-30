# Fixed decimals through an integer

`serialization.integer_format`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

Writing many numbers with a fixed number of decimals spends its time in the formatter, which works
with the exact value of each float. Integers are much easier to write. The obvious shortcut, to
multiply by a million and round, gives a different last digit once in a while.

## When to use it

- As a pattern for compiled code or array operations, where a check of a few comparisons is nearly
  free and the formatter is a call into a library.
- To see how a shortcut can be made safe: let it act only where it is provably right.

## Approach

Use the scaled integer when the possible error of the multiplication cannot change the result, and
the formatter otherwise.

## Baseline implementation

[baseline.py](baseline.py) calls `format(value, ".6f")` for each value.

## Optimized implementation

[optimized.py](optimized.py):

1. Multiply by the power of ten. Up to 22 places it is exact as a float, so there is one rounding,
   with an error of at most the result times 2^-53. Below 2^43 that is less than 2^-10.
2. Take the nearest integer. If the product is closer to it than 0.499, the exact product is closer
   than 0.5. Then the integer is the correctly rounded value, whatever the rule for ties.
3. Write the digits of the integer and put the point in.
4. Leave everything else to the formatter: values near a tie, products from 2^43 on, NaN,
   infinities, results of zero, where the sign must stay, and types other than `float`.

## Usage

```python
from experiments.serialization.integer_format import format_fixed

print(format_fixed([3.14159265, 0.0078125, -0.0000001]))
print(format_fixed([1.005, 2.675], places=2))
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench serialization.integer_format --quick
```

The texts must be equal. The time shows whether the check is worth it on your interpreter.

## Time complexity

O(n) for n values, as with the formatter. Only the constant differs.

## Space complexity

O(n) for the texts.

## Trade-offs

- In CPython this does not pay: the multiplication, the comparisons, the rounding and the joining of
  the text are separate steps of the interpreter, and the formatter is one call into compiled code.
- What is gained in compiled code depends on its formatter. Some already use shortcuts of this kind
  themselves.
- If fewer digits or a binary format are acceptable, that saves more than any way to write them.

## Limitations

- 1 to 22 decimals; `ValueError` otherwise.
- With six decimals, values beyond about 8.8 million always go to the formatter.
- The proof assumes that a float is an IEEE double and that the processor rounds to nearest.
- For one agreed text per value see `serialization.deterministic_numbers`.
- A pure function, safe in any thread; it blocks for the time it computes.

## Tests

`tests/experiments/serialization/integer_format` compares with the formatter on exact ties, the
neighbours of ties, random bit patterns with 1 to 22 places, zeros with a sign, the border of the
proven range and other types, and checks the error bound with exact fractions.
