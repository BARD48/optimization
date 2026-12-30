# Age the session before trusting a figure

`measurement.aged_session_check`

## Problem

A query is timed on new connections and is fast. In service the connections live for hours, and the
same statement, after it has run a few times on one of them, is slow.

## When to use it

- Before a timing becomes a baseline or a promise.
- Sessions are pooled and statements prepared.
- A fault shows only in long-running processes and cannot be reproduced by hand.

Take `database.custom_plan` to force the plan for one call once you know that the generic plan is
the cause; this check is how you find out.

## Approach

Run the statement once on several new sessions. Then run it many times on one session, with the same
parameters, and time every repetition. Report the repetition from which the time stayed different,
and, if you give a `mark`, the repetition at which something else changed, such as the kind of plan.

## Baseline implementation

[baseline.py](baseline.py) times the first execution on new sessions and reports the median.

## Optimized implementation

[optimized.py](optimized.py): `aged_vs_fresh(open_session, run, repetitions=20, mark=None)`. A
change needs the repetition itself, the median of a window from it and the median of the rest to be
beyond `ratio` times the fresh median, so single slow runs do not count. It works in both directions.

For PostgreSQL a mark can read `pg_prepared_statements.generic_plans` of the session.

## Usage

```python
from contextlib import nullcontext

from velopt.measurement import aged_vs_fresh

now = [0.0]


def run(session):
    session[0] += 1  # executions on this session
    now[0] += 0.5 if session[0] > 5 else 0.1


report = aged_vs_fresh(lambda: nullcontext([0]), run, clock=lambda: now[0])
print(report.changed_at, report.usable_as_baseline)
```

## Benchmark

```bash
velopt bench measurement.aged_session_check --quick
```

Simulated statements, about a third of which turn slow after some executions. Both report the same
fresh median; only `found` says which of them turned slow.

## Time complexity

`fresh_sessions + repetitions` executions; finding the change is O(repetitions² log repetitions),
which is nothing for tens of repetitions.

## Space complexity

O(repetitions).

## Trade-offs

- It costs more runs than a quick timing, and the statement should be safe to repeat.
- Timing alone is noisy. With a mark such as the plan kind the verdict does not depend on the clock.
- A state that needs thousands of executions, or other statements in between, is not reached with
  the defaults.

## Limitations

- It tells that and when, not why.
- Writes change the data between repetitions; measure them with a rollback.
- Slow states that are shared by all sessions look like the fresh figure.
- Runs in the calling thread; errors of the callbacks pass through. `ValueError` for bad settings.

## Tests

`tests/measurement/aged_session_check` plants changes with an injected clock, feeds outliers, checks
that the sessions are closed, and switches a real PostgreSQL session from a custom to a generic plan.
