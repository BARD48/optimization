# Split a test run and prove that nothing fell out

`measurement.split_run_check`

## Problem

A long suite is split into parts that run at the same time, each chosen by a pattern or a folder. A
new file matches none of them. It is never run, all parts are green, and nobody notices for months.
A part that dies half way or collects nothing can look green too.

## When to use it

- A test run, a set of checks or any other list of jobs is split over processes or machines.
- The parts are chosen by folders, names or marks that people maintain by hand.

## Approach

Collect the whole list once. Give every item to exactly one part. Let each part report what it
really ran, and require the union of the reports to be the collected list, without doubles, with
every part at its end.

## Baseline implementation

[baseline.py](baseline.py) gives each part a pattern and is green if every exit code is zero.

## Optimized implementation

[optimized.py](optimized.py):

1. Rules name the parts that must stay together, for example those that need a server. All that no
   rule matches is spread over further parts: the longest first, each to the part with the least time.
2. Durations of earlier runs only move items between parts. An item without one counts as the median.
3. The plan follows from its arguments alone, so a part can be planned again and repeated alone.
4. `check_split` names what was not run, ran twice or ran in another part; parts without a report,
   that ended early, ran nothing or skipped everything; and, with a second collection, what appeared
   or vanished meanwhile.
5. Skipped is not the same as not run: a skipped item was reached and is counted as such.
6. `part_resources` gives each part a folder and a range of ports from its number, so that the parts
   share no state.

## Usage

```python
from velopt.measurement import PartReport, check_split, plan_split

tests = ["a.py::one", "a.py::two", "b.py::one", "db.py::one"]
plan = plan_split(tests, parts=2, rules=[("database", lambda item: item.startswith("db"))])
reports = [PartReport(part.number, part.items) for part in plan.parts]
print(check_split(plan, reports).complete)
print(check_split(plan, reports[1:]).problems)
```

With pytest: collect with `pytest --collect-only -q` and read it with `pytest_collected`; run each
part with `pytest -v` and the node ids of the part (from an `@file` of arguments where the command
line would be too long), and turn output and exit code into a report with `pytest_report`. Never
start pytest with an empty list of ids: it then runs everything. `pytest_file` gives the file of an
id, for rules.

## Benchmark

```bash
velopt bench measurement.split_run_check --quick
```

A suite has a folder that no pattern knows. `not_run_although_green` counts its tests;
`longest_part_s` shows the balance by patterns and by durations. The durations are made up.

## Time complexity

O(n log n + n × parts) to plan n items, O(n) to check.

## Space complexity

O(n).

## Trade-offs

- It needs one collection before the run, which costs as much as importing the whole suite.
- Balancing by item can spread one file over several parts, so that an expensive setup for a module
  runs several times. Use a rule, or split a list of files instead of a list of tests.
- A check that must not pass when data is missing: see
  [fail_closed_gate](../fail_closed_gate/README.md). To require an amount of work inside one run:
  [effect_counters](../effect_counters/README.md).

## Limitations

- The check knows what the parts report. A runner that reports items without running them deceives it.
- The collection is the truth: a file that the collector does not find is missing from both sides.
- `complete` says nothing about failures; look at the exit codes for those.
- `pytest_report` reads the text of `pytest -v`. Plugins that change that output, or run tests in
  parallel within a part, need a report of their own.
- Ports are reserved by arithmetic only. Another program may hold one.
- `ValueError` for a repeated item, a rule that matches nothing, impossible durations or ports.

## Tests

`tests/measurement/split_run_check` checks on random lists that the parts are the whole for any
durations, the balance bound, determinism, every kind of gap, the pytest helpers, and runs pytest in
parts on a small folder.
