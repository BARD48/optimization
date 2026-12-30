# Differential test

`measurement.differential_test`

## Problem

A function was rewritten to be faster, four examples pass, and it goes live. The examples were
chosen by the author of the new code, who did not think of the cases that the new code gets wrong.

## When to use it

- An optimised function replaces one that is known to be right, or that defines what is right.
- Two implementations must agree: Python and native, with and without a library.
- A bug report has a huge input, and you want the small one inside of it.

## Approach

The old function is the test. Make up inputs by the hundred with a seeded generator, add the hard
ones you know, and compare what both functions do, errors included. When they differ, simplify the
input step by step as long as they still differ.

## Baseline implementation

[baseline.py](baseline.py) compares the results for a handful of examples.

## Optimized implementation

[optimized.py](optimized.py):

1. Runs the hard inputs first, then `runs` generated ones. Each call gets its own deep copy.
2. Compares returned values with `equal`, and exceptions by their type.
3. For the first difference, tries simpler inputs: shorter lists and texts (halves, quarters, single
   items), numbers closer to zero, fewer keys. Equal numbers are also changed together, because
   duplicates are often the point. The first input that still differs replaces the old one, and the
   search starts again from there.
4. Stops when nothing simpler differs, or after `max_shrinks` attempts.

## Usage

```python
from velopt.measurement import compare_functions


def slow(values):
    return sorted(set(values))


def fast(values):
    return sorted(dict.fromkeys(values)) if len(values) < 8 else sorted(values)


difference = compare_functions(
    slow,
    fast,
    generate=lambda pick: ([pick.randrange(20) for _ in range(pick.randrange(15))],),
    hard=[([],), ([1, 1],)],
)
print(difference)
```

In a test: `assert (difference := compare_functions(...)) is None, difference`.

## Benchmark

```bash
velopt bench measurement.differential_test --quick
```

One right version of a sort and five with planted mistakes. Both variants must accept the right one;
`mistakes_found` counts the wrong ones that were noticed. The time is that of the test itself.

## Time complexity

O(runs + max_shrinks) calls of both functions, and as many copies of the input.

## Space complexity

O(size of one input and its results).

## Trade-offs

- It needs a reference. Without one, test properties of the result instead. If the reference does not
  repeat itself, see `measurement.self_disagreement`.
- The generator decides what can be found. Make small values and small ranges likely, so that
  duplicates and borders appear.
- Slow functions limit the number of runs. Put known hard inputs into `hard`.

## Limitations

- No difference found is not a proof that there is none.
- Shrinking knows numbers, text, bytes, lists, tuples, dictionaries and sets. A tuple keeps its
  length; named tuples and other objects stay as they are. The simplest input is the simplest *it
  found*.
- A shrunk input may be one your generator would never make, such as an unsorted list. Let both
  functions refuse such input alike, or set `max_shrinks=0`.
- A result that is not equal to itself (`nan`) counts as a difference; pass your own `equal`.
- Changes that a function makes to its arguments are not compared. For coroutines or generators,
  wrap the function so that it returns the final value.
- `TypeError` if an input is not a tuple, `ValueError` for negative limits. `KeyboardInterrupt` and
  other exits are not caught.

## Tests

`tests/measurement/differential_test` plants mistakes and checks that the smallest known input is
found, compares exceptions by type, and covers changed arguments, limits, repeatability and custom
equality.
