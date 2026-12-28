# Predicting the size of a result

`reliability.size_prediction`

## Problem

A few characters such as `9**9**9`, `1 << 10**12` or `'x' * 10**15` ask for a result that takes all
memory or hours of work. One operation of the interpreter does it all, so no timeout, signal or
other thread can stop it, and a check of the result comes too late.

## When to use it

- A formula comes from outside: a calculator field, a configuration file, a tool that a language
  model calls.
- You compute a power, shift or repetition with numbers that you did not choose.

## Approach

The number of bits of a power, a shift or a product, and the length of a repeated text, follow from
the operands. Compute that number first, compare it with a limit, and only then do the work.

## Baseline implementation

[baseline.py](baseline.py) calls `eval` without built-in names and checks the size of the result.
That neither bounds the work nor makes `eval` safe.

## Optimized implementation

[optimized.py](optimized.py):

- `bounded_power(base, exponent)` refuses when even the smallest possible result, `(bits of base -
  1) * exponent + 1` bits, is above the limit. Otherwise the result has less than twice the allowed
  bits, is cheap to compute, and is then measured exactly.
- `bounded_eval(expression)` parses the text with `ast` and evaluates it without recursion, operands
  first. Only number and text literals and arithmetic operators are known. Every step is checked,
  so a chain of products, as in a factorial, stops at the first step that is too large.

## Usage

```python
from velopt.reliability import TooLarge, bounded_eval, bounded_power

print(bounded_eval("(2**10 + 24) / 8"))
print(bounded_power(7, 100))
try:
    bounded_eval("9**9**9")
except TooLarge as error:
    print("refused:", error)
```

| Argument | Default | Limits |
|---|---|---|
| `max_bits` | 10 000 | every integer on the way, about 3000 decimal digits |
| `max_text` | 10 000 | every text on the way, in characters |
| `max_length` | 1000 | the expression itself, in characters |

Run the example with `velopt demo reliability.size_prediction`.

## Benchmark

```bash
velopt bench reliability.size_prediction --quick
```

A list of ordinary expressions with a few huge ones among them. Both ways must give the same values
and refuse the same expressions. The baseline computes the huge ones first.

## Time complexity

O(n) steps for an expression of n characters, each on operands of at most `max_bits` bits or
`max_text` characters. The baseline has no bound.

## Space complexity

O(n) values, each within the limits.

## Trade-offs

- For small ordinary expressions this evaluator is slower than `eval`, which is compiled code.
- The limit holds for every step, so `2**100000 % 7` is refused although its result is small. For
  that, Python's three-argument `pow` is the right tool.

## Limitations

- No names, calls, comparisons, lists, formatting or complex numbers. `True` is not a number here.
- `TooLarge` is a kind of `ExpressionError`, which is a `ValueError`. Errors of the arithmetic, such
  as `ZeroDivisionError`, `OverflowError` for floats and `TypeError` for `1.5 << 2`, are Python's.
- Raising `max_bits` raises the time of a single multiplication or division, which grows faster
  than the number of bits.
- No shared state: safe from threads and async code. One call cannot be cancelled, but is short.

## Tests

`tests/reliability/size_prediction` compares random expressions with Python itself, checks powers
exactly at the limit, and covers nested powers, shifts, repetition, long products, deep nesting and
everything that must be refused.
