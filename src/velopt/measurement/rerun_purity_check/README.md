# Run the same input twice

`measurement.rerun_purity_check`

## Problem

A library keeps state for the whole process. The second time the same input is processed, the result
is another one: a line is dropped as "seen", a setting stayed changed, a table grew. Tests process
each input once, often in a fresh process, and never see it.

## When to use it

- A long-running worker processes many items with a library you did not write.
- Results are cached or compared by digest, so they must not depend on what ran before.

Take `measurement.differential_test` to compare two implementations on the same input, and
`measurement.fresh_process_run` when you want every run to start clean.

## Approach

Process all inputs, then all of them again in a shuffled order, in the same process and without a
result cache. Compare each second result with the first and stop at the first difference.

## Baseline implementation

[baseline.py](baseline.py) processes each input once in a process of its own.

## Optimized implementation

[optimized.py](optimized.py): `check_rerun(function, inputs, digest=repr, seed=0)`. The report names
the first input that differs, the input processed just before it, and both digests.

## Usage

```python
from velopt.measurement import check_rerun

seen = set()


def count_new_words(text):
    words = set(text.split()) - seen
    seen.update(words)
    return len(words)


print(check_rerun(count_new_words, ["a b", "b c", "d"]))
```

## Benchmark

```bash
velopt bench measurement.rerun_purity_check --quick
```

A cleaner with a planted memory. Both give the same first results; `leaks_found` is the point. The
first variant mostly times the start of processes.

## Time complexity

Two calls per input.

## Space complexity

One digest per input and one copy of the current input.

## Trade-offs

- It costs a second pass. Run it on a sample of typical inputs in a test, not in service.
- State that only shows after thousands of items, or between particular inputs that the two orders
  do not put together, is missed. Try other seeds.

## Limitations

- A clean result is not a proof.
- State shared with other threads of the process makes the check flaky; run it alone.
- Results that differ on purpose (times, random ids) need a digest that leaves them out.
- A function with its own result cache passes trivially.
- Inputs must be deep-copyable. Exceptions are compared by their type.

## Tests

`tests/measurement/rerun_purity_check` covers planted leaks of several kinds, a clean function, the
named neighbour, the seeded order, errors, mutated inputs and the baseline in real processes.
