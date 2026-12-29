# A count that may only fall

`measurement.ratchet_gate`

## Problem

The code has three hundred queries inside of loops, or uncached reads, or tests that take too long.
"None allowed" cannot be switched on. Without a rule, ten are added while somebody removes eight.

## When to use it

- A costly pattern occurs often, can be counted by a program, and is reduced over months.
- The count can run on every change and a file under version control can hold the state.

## Approach

Compare with what there is today. More fails and says what is new. Less passes, and the baseline is
lowered by an explicit command so that the gain stays. Never take a count that did not happen for
a count of zero.

## Baseline implementation

[baseline.py](baseline.py) compares each count with a number in a script.

## Optimized implementation

[optimized.py](optimized.py):

1. A counter returns how many files it saw and each instance with its place and text.
2. An instance is known by a digest of its text with spaces collapsed. Moving it changes nothing;
   replacing one by another is new, although the count is the same.
3. `check_ratchet` compares. No files, far fewer files, nothing matched where something did, an
   error, or a counter that is missing are problems, not zeros.
4. `update_ratchet` writes the baseline if nothing is new and nothing is wrong: sorted, one
   instance per line, replaced in one step.
5. An `Allowed` instance has a reason and a last day. It does not enter the baseline, so it is new
   again the day after.

## Usage

```python
import tempfile
from datetime import date
from pathlib import Path

from velopt.measurement import check_ratchet, line_counter, update_ratchet

code = {"orders.py": "row = db.fetch_one(query)\n"}
counters = {"single fetch": line_counter(code.items, r"\.fetch_one\(", sample="x.fetch_one(q)")}
with tempfile.TemporaryDirectory() as folder:
    baseline = Path(folder) / "ratchet.json"  # in real life: a file under version control
    update_ratchet(counters, baseline, today=date(2026, 1, 1))
    code["users.py"] = "user = db.fetch_one(other_query)\n"
    report = check_ratchet(counters, baseline, today=date(2026, 1, 2))
    print(report.exit_code, [(item.text, item.places) for item in report.new])
```

| Exit code | Meaning |
|---|---|
| 0 | nothing new; `fallen` asks for an update |
| 1 | something new |
| 3 | a count or the baseline is not to be trusted |

`cleared=[...]` says that the last instance of a pattern is gone, `retired=[...]` that a pattern is
no longer counted.

## Benchmark

```bash
velopt bench measurement.ratchet_gate --quick
```

Changes to made-up code. For plain additions, removals and moves a fixed number says the same. It
passes a swap and a counter that finds no files; `wrong_verdicts` counts those.

## Time complexity

O(size of what the counters read + instances × exceptions + instances log instances).

## Space complexity

O(instances).

## Trade-offs

- A changed line that still has the pattern counts as new, also when only a variable was renamed.
  That asks its author to look at it, or to update after removing something else.
- The baseline is one more file that changes. Two branches that each remove instances merge line by
  line, unless they touch neighbouring lines.
- `update_ratchet` lowers, it does not accept new instances. To accept one on purpose, write an
  exception.

## Limitations

- **The gate is as good as its counters.** A counter that misses a form of the pattern reports a
  fall. `line_counter` checks its sample, not every form.
- Equal texts cannot be told apart: all places with a new text are listed. A line with two matches
  counts twice.
- Fewer than `min_files_share` of the files of the baseline is a problem; a smaller loss of files
  is not noticed.
- Somebody who can edit the baseline file can raise it. Review changes to it.
- Concurrent updates are not locked. The file holds up to the first 100 signs of each instance.
- `ValueError` for an exception without a reason; `OSError` if the file cannot be written. Errors
  of counters become problems.

## Tests

`tests/measurement/ratchet_gate` covers moves, additions, swaps, falls and their recording, every
way in which a count does not take place, exceptions and their dates, the form of the file, a
failed write and random changes against plain counting.
