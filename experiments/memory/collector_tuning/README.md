# Collector tuning

`memory.collector_tuning`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

Python's cycle collector starts after a certain number of new container objects and looks through
them for unreachable cycles. While a large structure is built, nothing is garbage, and the search is
repeated many times in vain.

## When to use it

- A program builds a very large structure of lists, tuples and dictionaries in one go, for example
  an index at its start.
- You have measured that collections take a noticeable share of that time.
- One thread does it, and nothing else in the process depends on regular collections meanwhile.

## Approach

Raise the threshold for the block that builds, and restore it right afterwards. Optionally take the
objects that exist already out of the collector's sight (`gc.freeze`).

## Baseline implementation

[baseline.py](baseline.py) leaves the settings as they are.

## Optimized implementation

[optimized.py](optimized.py), `tuned_collector(threshold, freeze=False)`: a context manager that sets
the first threshold, and restores all thresholds when the block ends, also by an exception.

## Usage

```python
from experiments.memory.collector_tuning import tuned_collector

with tuned_collector(threshold=100_000):
    index = [{"id": n, "links": [n + 1, n + 2]} for n in range(50_000)]
print(len(index))
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench memory.collector_tuning --quick
```

A table of small records is built with default settings, with a raised threshold, with `gc.freeze`
besides, and without automatic collections. The tables are compared, and `collections` counts how
often the collector ran.

## Time complexity

The building itself is unchanged. What is left out are repeated passes over new objects.

## Space complexity

Unchanged: the same objects are built. Cyclic garbage made in the block stays until later.

## Trade-offs

Why it is not recommended as a rule:

- **No memory is saved.** Only time is, and only while a large number of containers is built. For
  small structures the benchmark shows no clear difference.
- The settings belong to the whole process. Other threads then collect less often as well, and
  cyclic garbage of theirs piles up.
- Building fewer objects helps more, and helps memory too: see `memory.compact_records`,
  `memory.slotted_objects` and `memory.packed_pairs`.
- `freeze` adds little for a single build. Its proper use is before `fork` in a server with worker
  processes, once, without the unfreezing at the end.
- The collector changes between Python versions, so a threshold that fits one may not fit the next.

## Limitations

- Use it from one thread. Overlapping blocks in two threads restore the thresholds in the wrong order.
- With `freeze`, **everything** is unfrozen at the end, also what your program froze earlier for
  another reason.
- With `threshold=0`, cyclic garbage of the block is only found by the next collection after it.
- A negative threshold raises `ValueError`. Whether the collector is enabled is left alone.
- Interpreters without this collector ignore or lack these settings.

## Tests

`tests/experiments/memory/collector_tuning` checks the settings inside, after, after an error and
nested, equal results with fewer collections, and that garbage is still found afterwards.
