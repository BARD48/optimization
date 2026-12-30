# Slots for scheduled runs

`reliability.schedule_slots`

## Problem

A loop that runs a job and then sleeps for an hour starts a little later each time, because the job
itself takes time. When a second process runs the same loop, for availability or by accident, every
report is sent twice. After a night of downtime, some schedulers run everything they have missed at
once.

## When to use it

- Work belongs to scheduled times: hourly reports, nightly clean-up, polling.
- More than one process on a machine may offer to do it, but it must be done once.

## Approach

Compute the scheduled time from the period, never from the previous run. Let a unique record decide
who gets it. After a pause, run only the latest slot. While a run is still going on, do not start
another one.

## Baseline implementation

[baseline.py](baseline.py) behaves like `while True: run(); sleep(period)`, in each process.

## Optimized implementation

[optimized.py](optimized.py), class `SlotClaimer`, keeps one row for each job in an SQLite file:

- `claim(job, period)` looks at the row, and only if a slot seems free takes the write lock and
  looks again. It returns a `SlotClaim` or `None`.
  `claim.slot` is the scheduled time, `claim.missed` the number of slots that nobody ran.
- `finish(claim)` ends the run. Slots that began while it ran are skipped.
- `renew(claim)` extends the lease of a long run. A run whose process died is replaced after the
  lease.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import SlotClaimer

with tempfile.TemporaryDirectory() as folder:
    claimer = SlotClaimer(Path(folder) / "slots.db", lease=600)
    for attempt in range(3):  # in real life: every few seconds, in every process
        claim = claimer.claim("hourly report", period=3600)
        if claim is None:
            print("nothing to do")
            continue
        try:
            print("report for the hour that began at", claim.slot)
        finally:
            claimer.finish(claim)
```

`offset` moves the schedule, for instance to a quarter past; `reliability.stable_spread` computes
one. Run the example with `velopt demo reliability.schedule_slots`.

## Benchmark

```bash
velopt bench reliability.schedule_slots --quick
```

Three simulated processes poll for the same jobs. Both ways must cover every slot. Reported are the
number of runs, the number of slots, and how late in its slot the latest run began.

## Time complexity

O(1) for each call: one short transaction in the file.

## Space complexity

One row for each job.

## Trade-offs

- Somebody has to ask regularly. The start is late by up to the distance between two questions.
- If every missed slot matters, for instance one export for each day, collapsing them is wrong. Use
  `claim.missed` to do the work for them, or keep a table of days.
- A single process whose runs may drift needs none of this.

## Limitations

- SQLite works for the processes of one machine. Do not put the file on a network share. For several
  machines, keep the same row in a database server and use its clock.
- If the process dies in the middle, the slot counts as run. It is not repeated; the next slot runs
  after the lease has ended.
- A run that goes on after its lease has expired may overlap with the next one. `renew` and `finish`
  return `False` then.
- A clock that is set back causes a pause, not a second run. A clock that is wrong by more than
  `max_ahead` and then corrected starts again at the current slot.
- Slots are counted in seconds since the epoch, so a daily job moves by an hour in local time when
  clocks change.
- `sqlite3.OperationalError` if the file cannot be written or stays locked for 30 seconds. Calls
  block: from async code, use a thread.

## Tests

`tests/reliability/schedule_slots` covers threads that compete for each slot, a schedule without
drift, missed and skipped slots, lost leases, clocks set forward and back by little and by much, and
changed periods.
