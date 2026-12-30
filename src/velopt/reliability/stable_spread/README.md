# Spreading periodic work

`reliability.stable_spread`

## Problem

Hundreds of jobs run "every hour", and all of them start at the full hour. For a minute, the
database and the services behind them are overloaded; for the rest of the hour they are idle. A
random delay helps little: it is a new one after each restart, so two runs of the same job may lie
almost two periods apart or directly behind each other.

## When to use it

- Many jobs, customers or machines do the same periodic work.
- Nobody cares at which minute exactly, as long as the distance is right.

## Approach

Take the place in the period from a hash of the job's name. It needs no storage and no agreement
between machines, stays the same for ever, and is spread evenly over many names.

## Baseline implementation

[baseline.py](baseline.py) starts each job when the period begins.

## Optimized implementation

[optimized.py](optimized.py), two pure functions:

- `spread_offset(identity, period)` reads eight bytes of a BLAKE2b hash as a share of the period.
- `next_run(identity, period, now)` is the first due time after `now`.

## Usage

```python
import time

from velopt.reliability import next_run, spread_offset

print(spread_offset("customer-17", 3600))  # the same number everywhere
now = time.time()
due = next_run("customer-17", 3600, now)
print("wait", round(due - now), "seconds, then run and ask again")
```

Run the example with `velopt demo reliability.stable_spread`.

## Benchmark

```bash
velopt bench reliability.stable_spread --quick
```

Both plan the next two starts of many hourly jobs. Each job must start once within the next period
and again exactly one period later. Reported is the largest number of starts in one second.

## Time complexity

O(length of the name) for the hash.

## Space complexity

O(1).

## Trade-offs

- For a few jobs, chance may put two of them close together. Give those fixed times by hand.
- Results of all jobs are no longer from the same moment.
- Computing a hash is slower than a division, which does not matter next to any real job.

## Limitations

- Spread evenly means the number of starts, not their work. One very large job is still a peak.
- When the period changes, a job keeps its relative place but not its times: the distance to the
  first run of the new schedule is anything up to one new period.
- The time scale is that of `now`. Seconds since the epoch know no time zones, so "daily" is a
  fixed second of the day in UTC and moves by an hour in local time when clocks change.
- It says when, and does not make sure that only one process runs the job. See
  `reliability.schedule_slots`.
- `ValueError` for a period below 1. Pure functions, safe everywhere.

## Tests

`tests/reliability/stable_spread` fixes known results so that no change can move all jobs, checks
the spread over many names, and that due times are later than `now`, one period apart and
independent of when one asks.
