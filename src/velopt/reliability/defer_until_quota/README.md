# Defer work until the allowance is new

`reliability.defer_until_quota`

## Problem

An owner has used up the allowance of the day or month. Its queued work is still prepared at full
cost, refused at the end, retried, and finally marked as failed, although it only had to wait.

## When to use it

- A queue of background work, an allowance per owner per calendar period, and a way to read what
  is left that is much cheaper than the work.

For a sliding quota of a few seconds use `concurrency.rate_window`, which waits in line; this
technique is for waits of hours, where the job goes back to the queue.

## Approach

Ask what is left before the expensive step. If nothing is, move the job to the start of the next
period in a stated time zone, without failing it and without charging an attempt.

## Baseline implementation

[baseline.py](baseline.py) runs the step and retries on refusal until the attempts are used up.

## Optimized implementation

[optimized.py](optimized.py), `QuotaDeferral`: `check` reads the allowance; `run` also turns a
`QuotaExhausted` of the step into a deferral. Each owner restarts at a fixed offset, taken from a
hash of its name, so that they do not all start at midnight. An allowance that cannot be read has
one meaning, chosen with `when_unreadable`.

## Usage

```python
from datetime import UTC

from velopt.reliability import Deferred, QuotaDeferral

gate = QuotaDeferral(lambda owner: 0, tz=UTC, period="month")
outcome = gate.run("acme", lambda: "expensive work")
if isinstance(outcome, Deferred):
    print("set the job's run time to", outcome.until, "and keep its attempt count")
```

Run the example with `velopt demo reliability.defer_until_quota`.

## Benchmark

```bash
velopt bench reliability.defer_until_quota --quick
```

A queue over eight owners, half of them without allowance. Both variants must finish the same
jobs with the same results. Look at `prepared`, `failed` and `deferred`.

## Time complexity

O(1) per job besides the read.

## Space complexity

O(1).

## Trade-offs

- Every job costs one extra read. If owners almost never run out, that is all it does.
- An allowance raised in the middle of a period does not wake deferred jobs; set their run time
  back yourself.

## Limitations

- The check and the use are two steps; concurrent jobs can use the rest in between, which is why
  the step should raise `QuotaExhausted`.
- Your queue must honour the answer: if it counts attempts when a job is claimed, give that one
  back.
- On Windows, named time zones need the `tzdata` package; `datetime.UTC` always works.
- `ValueError` for an unknown period or policy, a spread of a day or more, or a wait of zero.

## Tests

`tests/reliability/defer_until_quota` uses an injected clock: period starts across clock changes
and year ends, the spread, unreadable allowances, other owners and refusals from the step.
