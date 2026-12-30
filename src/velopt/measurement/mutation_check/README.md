# Mutation check

`measurement.mutation_check`

## Problem

A new, faster function is compared with the old one, and the test passes. It would also pass if the input
were always sorted, if an exception were swallowed, or if both sides called the same function by mistake. A
test that cannot fail proves nothing, and it looks exactly like one that proves everything.

## When to use it

- One test carries a lot of weight: the equality test of a rewritten function, the guard of a calculation.
- A test is new and has never been seen to fail.
- The function is small and its test is quick.

## Approach

Change the code in one small place, run the test, and expect it to fail. Do so for every place. The changes
that nobody notices show what the test does not look at.

## Baseline implementation

[baseline.py](baseline.py) runs the test once on the correct code and believes it.

## Optimized implementation

[optimized.py](optimized.py):

1. The source of the module is read and parsed, never written.
2. Each operator, comparison, `and`, `or` and `not` is swapped, and each number and truth value is changed,
   one at a time and in the order of the source. Text, annotations and code under
   `if __name__ == "__main__"` are left alone.
3. The check must pass on the unchanged code first, and it must import the module at all.
4. Each fault gets a new process. An import hook there hands out the changed source in place of the file. An
   error or `False` means that the fault was caught.
5. A check that takes longer than `timeout` is ended and listed apart: a changed loop may never end.
6. A fault that makes no difference can be excluded by its name, which does not depend on line numbers.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.measurement import survivors

with tempfile.TemporaryDirectory() as folder:  # normally: your package and your tests
    Path(folder, "prices.py").write_text(
        "def total(prices):\n    return sum(price for price in prices if price > 0)\n"
    )
    Path(folder, "check_prices.py").write_text(
        "from prices import total\n\n\ndef check():\n    assert total([1, 2, -5]) == 3\n"
    )
    report = survivors("prices", "check_prices:check", path=[folder], workers=2)

for mutant in report.survived:
    print("not noticed:", mutant)
print(len(report.caught), "caught,", len(report.timed_out), "ended")
```

Here `price > 0 -> price >= 0` survives. A price of zero adds nothing, so it is equal to the original: pass
its name in `exclude`. To run tests of pytest, write a check that returns
`pytest.main(["-q", "tests/test_prices.py"]) == 0`.

## Benchmark

```bash
velopt bench measurement.mutation_check --quick
```

A function has a weak check and a thorough one, and both pass. The figures are the planted faults that each
check misses.

## Time complexity

One new process and one run of the check for each fault, divided by `workers`.

## Space complexity

The source once for each fault, and `workers` interpreters at a time.

## Trade-offs

- It is slow: hundreds of processes for a large module. Name the `functions` that matter, and do not run it
  with every change.
- Survivors need a person to look at them. Many are harmless.
- To compare two implementations with many inputs in the first place, use
  [differential_test](../differential_test/README.md). This tool then tells whether that comparison can fail.

## Limitations

- Only small faults of the kinds above. A test that catches them all can still miss a wrong idea.
- Modules with Python source only. The check runs in a new process, so functions of the running script or
  of a notebook cannot be tested.
- A changed limit can make a loop eat memory until `timeout`. Keep that short.
- The check really runs. Do not use it on code that deletes files or calls services.
- Processes that the check itself starts are not ended after a timeout.
- `CheckFails` if the check fails on the unchanged code, takes too long, or never imports the module.
  `ValueError` for unknown modules, functions or excluded names, nothing to change, or too many mutants.
- Safe for threads.

## Tests

`tests/measurement/mutation_check` compares the list of faults with one written by hand, compiles every changed
source, and covers survivors, endless loops, excluded names, packages, wrong checks, the untouched file, and
the order with several workers.
