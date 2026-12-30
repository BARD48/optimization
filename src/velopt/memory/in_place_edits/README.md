# In-place edits

`memory.in_place_edits`

## Problem

A table goes through a chain of small steps: strip, convert, rename, filter. Each step returns a
changed copy so as not to surprise anybody. With ten steps the table is copied ten times, and two
versions of it are in memory all the time.

## When to use it

- Several steps in a row on a table that fits in memory, where only the final result is needed.
- Steps that need the whole table. If each row can be handled alone, stream it instead
  (`memory.streamed_table`).

## Approach

Copy once at the entrance, then let all steps edit that one copy, which nobody else can see. When
the caller says that it does not need the original, skip that copy too.

## Baseline implementation

[baseline.py](baseline.py) gives each step a fresh copy.

## Optimized implementation

[optimized.py](optimized.py):

1. `apply_edits(table, steps)` copies the rows once and passes the same table to every step. The
   caller's table stays as it was.
2. `apply_edits(Owned(table), steps)` edits the table itself. `Owned` is a visible promise at the
   place of the call, and it works once: using it again raises `AlreadyHandedOver` instead of
   editing an edited table.
3. A step that returns something was written for the copying style. Its result would be lost, so it
   raises `TypeError` with the number and name of the step.

## Usage

```python
from velopt.memory import Owned, apply_edits


def convert(table):
    for row in table:
        row[1] = int(row[1])


def only_positive(table):
    table[:] = [row for row in table if row[1] > 0]


rows = [["pen", "3"], ["ink", "0"]]
print(apply_edits(rows, [convert, only_positive]), rows)  # rows is unchanged
print(apply_edits(Owned([["pen", "3"]]), [convert]))  # no copy at all
```

Run the example with `velopt demo memory.in_place_edits`.

## Benchmark

```bash
velopt bench memory.in_place_edits --quick
```

A table is loaded and goes through eight steps, with a copy for each step, with one copy, and handed
over. The final tables must be equal.

## Time complexity

O(cells) for the one copy plus the work of the steps, instead of O(cells) for each step.

## Space complexity

One table besides the original, or none when it is handed over. The baseline holds two versions at a
time in addition to the original.

## Trade-offs

- There is no version from before a step any more. For an undo or to compare steps, copy where you
  need it.
- In-place steps are easier to get wrong than functions that return a new table: removing rows while
  looping over them skips some. Build a new list and assign it with `table[:] = ...`.
- For one or two steps on a small table, returning copies is simpler and costs little.
- Data frame libraries have their own rules for this; use those there.

## Limitations

- The copy covers rows, not cells. A cell that is a list is shared with the original, so keep cells
  to values that cannot change.
- `Owned` is a promise, not a proof: Python cannot tell whether somebody else still refers to the
  table. It checks the type (a list of lists, else `TypeError`) and that it is used once.
- If a step fails, its error passes through. A copied table is then discarded and the original is
  intact; a table that was handed over is half edited.
- One call belongs to one thread.

## Tests

`tests/memory/in_place_edits` compares random chains of steps with the copying version, and covers
the untouched original, handing over, failing steps, steps that return a value and wrong tables.
