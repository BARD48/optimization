# Stop storing series that nobody reads

`measurement.unread_series`

**An experiment. It saves storage and nothing else, and the question of tomorrow finds no data. Try
[label_budget](../../../src/velopt/measurement/label_budget/README.md) first.**

## Problem

Libraries and exporters report hundreds of series. A few of them are on a dashboard or in an
alert. All are collected, stored and backed up.

## When to use it

- Storage or a price per series is a real problem, and shorter retention does not solve it.
- All readers are known, and their text is in one place: dashboards, alert rules, recording rules,
  reports.
- Not where people investigate incidents with the same data. They need the series that nobody has
  looked at before.

## Approach

Collect the text of all readers and search it for the names of the stored series. A name that
appears nowhere is a candidate. Deleting too little costs storage, deleting too much costs data, so
every doubt keeps everything.

## Baseline implementation

[baseline.py](baseline.py) keeps each series.

## Optimized implementation

[optimized.py](optimized.py), `unread_series(stored, readers)`:

1. Every word of a text that has the form of a name counts as read, wherever it stands. JSON and
   URL escapes are decoded, or `\nup` would look like the name `nup`.
2. The parts of a histogram, a summary or a counter (`_bucket`, `_sum`, `_count`, `_total`,
   `_created`) stay as soon as one of them is read. Quantiles and averages need several of them.
3. A reader that cannot be read (`None`), is empty, selects names by a pattern, contains a template
   outside of label values and ranges, or mentions a piece such as `_total` from which a name could
   be put together, is a doubt. With one doubt, `drop` is empty, and `doubts` says why.
4. `now_needed(dropped, readers)` compares a drop list with the readers of today. Put it into the
   tests that run when a dashboard or a rule changes.

## Usage

```python
from experiments.measurement.unread_series import now_needed, unread_series

stored = ["wait_seconds_bucket", "wait_seconds_sum", "wait_seconds_count", "queue_length"]
readers = {"dashboard": 'rate(wait_seconds_bucket{job="$job"}[5m])'}

report = unread_series(stored, readers)
assert report.drop == ("queue_length",)
assert report.keep["wait_seconds_sum"] == "read by dashboard"

readers["alerts"] = "queue_length > 100"
assert now_needed(report.drop, readers) == {"queue_length": "read by alerts"}
```

Give it the queries, not whole dashboard files: titles and variables in those contain templates,
which are doubts. Fill in templates that stand for names before.

## Benchmark

```bash
velopt bench measurement.unread_series --quick
```

`names_kept` is what is left to store, `later_questions_lost` how many of 100 questions that nobody
had thought of find no data.

## Time complexity

O(c + s * p) for c characters of text, s stored names and p different words in the text that begin or
end with `_`. There are few of those.

## Space complexity

O(w + s) for w different words.

## Trade-offs

- It lowers storage and the work of the collector. No request of the application gets faster.
- **It is not recommended.** What is dropped cannot be brought back, and nobody knows today which
  series will explain the next failure. Shorter retention, a coarser step for old data and fewer
  labels save storage too, and keep something for every question.
- The list is right on the day it is made. Without the drift test, the next dashboard is empty.

## Limitations

- It finds the readers you give it. A query typed by hand, a notebook or another team is not in
  the list. If you cannot be sure, add a reader with the text `None`.
- A program that builds names out of parts without a template and without a recognisable piece is
  not noticed.
- A name mentioned in a comment, or defined by the recording rule that writes it, counts as read.
- Names of another form than letters, digits, `_` and `:` are always kept.
- It counts names, not series. One name with many labels can cost more than all the others.
- It raises nothing and changes nothing. Dropping is up to you.
- It looks one way only. The reverse fault is an alert that reads a series that nobody produces: it can
  never fire, and nothing says so. Compare the names that are used with the names that are produced.

## Tests

`tests/experiments/measurement/unread_series` checks families, escapes, each kind of doubt with the
harmless forms next to it, the drift test, and made-up telemetry whose needs are known.
