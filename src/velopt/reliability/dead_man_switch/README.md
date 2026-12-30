# Dead man's switch

`reliability.dead_man_switch`

## Problem

Alerts are sent when a job reports an error. One night the host of the job is gone, or its
scheduler, or the reporter itself. No error is reported, everything looks fine, and weeks later
somebody needs the backup.

## When to use it

- Something runs regularly and its absence matters: backups, clean-ups, imports, heartbeats.
- There is a second place that stays alive when the first one dies.

## Approach

Turn the message around. Healthy jobs say "I ran", and the watcher raises the alarm when such a
sign is overdue. Death, a lost network and a switched-off schedule all look the same to it, which is
the point.

## Baseline implementation

[baseline.py](baseline.py) alerts at the first error of a job and again when it has recovered.

## Optimized implementation

[optimized.py](optimized.py):

1. `expect(name, interval, grace=...)` begins to wait for the signs of a name. The first deadline
   also gets `startup_grace`, which ends with the first sign.
2. `sign(name)` moves the deadline to the time of the sign plus interval and grace.
3. `check()` alerts for each name whose deadline has passed, once. The next event of that name is
   "back", when a fresh sign arrives.
4. A sign that travelled carries the time at which it was given. If it is older than the latest one,
   or was given before anybody expected it, it is ignored. If it is newer but its own deadline has
   already passed, it does not end the alarm.
5. An alert that raises an exception does not count as given. It is repeated at the next look.

## Usage

```python
import time
from velopt.reliability import ExpectedSigns

signs = ExpectedSigns(lambda event: print("ALERT", event))
signs.expect("import", interval=0.05, grace=0.01)

signs.sign("import")  # the job calls this after each good run, over HTTP for instance
signs.check()  # the watcher calls this every few seconds
time.sleep(0.1)  # the job has died
signs.check()
print(signs.missing())
signs.sign("import")
```

Run the example with `velopt demo reliability.dead_man_switch`.

## Benchmark

```bash
velopt bench reliability.dead_man_switch --quick
```

Many jobs report over simulated time. Some begin to report errors, others die without a word. The
alerts about errors must be the same in both variants. The figure to look at is `noticed` out of
`dead_jobs`.

## Time complexity

`sign` is O(1), `check` is O(n) for n names.

## Space complexity

A few numbers per name.

## Trade-offs

- It knows that something is missing, not why. Keep the alerts on errors as well.
- In a monitoring system, an alert on "the rate is zero" stays silent if the series does not
  exist at all, because the job never started or was renamed. Test for absence too. Here
  `expect` does that: a name that never gave a sign is missing as well.
- A short grace finds a death sooner and gives false alarms when a run takes longer than usual.
- A sign says that the code reached that line. Give it after the work is done and checked, not at
  the start of the job.
- For a loop inside your own process, a watcher in that process is enough: see
  `reliability.supervised_loops` and `reliability.heartbeat_file`.

## Limitations

- **The watcher can die too.** Run it elsewhere, and let something watch it in turn, such as a
  service that expects a sign from it.
- Nothing happens between two calls of `check`. An alert is late by up to that time, and a silence
  that begins and ends between two looks is not reported.
- The state is in memory. After a restart of the watcher every name gets a new first deadline, and
  an alarm that was already given is given once more if the silence lasts.
- With the default clock, times from another process mean nothing. Pass `clock=time.time` and the
  sender's `time.time()` as `at`; clocks that differ by more than the grace cause false alarms.
- `sign` raises `KeyError` for a name that nobody expects, `expect` raises `ValueError` for times
  that make no sense. An exception of `alert` reaches the caller of `sign` or `check`.
- Thread-safe. `alert` runs under the lock, so keep it short or give it a time limit.

## Tests

`tests/reliability/dead_man_switch` moves a clock by hand through deadlines, start-up, late, early
and future signs, breaks the alert, follows a long random history, and checks from several threads
that there is one alert.
