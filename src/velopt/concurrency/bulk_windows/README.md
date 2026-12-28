# Hours for bulk work

`concurrency.bulk_windows`

## Problem

A re-index, an import or a mass mail starts when somebody starts it, usually in the busiest hours,
and competes with everybody who is waiting for an answer.

## When to use it

- The load has quiet hours that are known in advance.
- The bulk work consists of pieces, and nobody waits for the last one today.

## Approach

Ask a schedule before each piece. It is open at the allowed hours, closed during a pause, and can
be opened at once for a limited time when something is urgent.

## Baseline implementation

[baseline.py](baseline.py) is always open.

## Optimized implementation

[optimized.py](optimized.py):

1. A `BulkWindow` has a start, an end and weekdays. If the end is not after the start, the window
   goes on past midnight and belongs to the day on which it began.
2. `is_open()` looks at what the clock on the wall shows in the schedule's zone. When the clock is
   changed, a skipped hour is missing and an hour that comes twice counts both times.
3. `pause()` closes the schedule, for a time or until `resume()`. It wins over everything else.
4. `override(duration)` opens it at any hour. It ends by itself, so nobody has to remember it.
5. `next_opening()` collects the moments at which something can open, the starts of the windows and
   the changes of the clock, and returns the first one that is open.
6. Only starts are held back. A piece that is running when a window closes ends in peace.

## Usage

```python
import asyncio
from datetime import time, timedelta

from velopt.concurrency import BulkSchedule, BulkWindow

nights = BulkWindow(time(22), time(6))
weekend = BulkWindow(time(0), time(0), days=[5, 6])
schedule = BulkSchedule([nights, weekend])  # zone=ZoneInfo("Europe/Paris")


async def reindex(pages):
    for page in pages:
        await schedule.wait_until_open()
        print("page", page)


print("open:", schedule.is_open(), "next opening:", schedule.next_opening())
schedule.override(timedelta(minutes=30))
asyncio.run(reindex(range(3)))
```

## Benchmark

```bash
velopt bench concurrency.bulk_windows --quick
```

A bulk job that begins on a Monday morning, on a simulated clock. Compare how many pieces run in
the busy hours and when the job is done. The time shown is what asking the schedule costs.

## Time complexity

`is_open` is O(windows). `next_opening` is O(windows × 15 days) and is needed only while the
schedule is closed.

## Space complexity

O(windows).

## Trade-offs

- The job takes longer, often by days. Look at `next_opening` before you promise a time.
- Fixed hours are a guess about the load. If live traffic can be observed, use
  `concurrency.yield_to_foreground`, which also uses quiet minutes in the middle of the day. Both go
  well together.
- When a window opens, everything that waited starts at once. Limit how many pieces run at a time.

## Limitations

- Keep the pieces short: a piece that starts a minute before the end runs into the busy hours.
- An override does not end a pause. Call `resume()` first.
- The schedule follows the system's wall clock, also when that is corrected. Pauses and overrides
  are kept in memory and in one process only.
- `next_opening` looks 15 days ahead and assumes at most one change of the clock in a day. Turn its
  result into UTC before you compare it with times of another zone: in an hour that comes twice,
  Python calls them unequal even if they are the same moment.
- `ValueError` for impossible days, times of a window with a zone, moments without a zone and
  negative durations. A zone from `zoneinfo` needs a zone database, which Windows does not have
  without the `tzdata` package.
- Safe to call from several threads.

## Tests

`tests/concurrency/bulk_windows` compares the next opening with a search minute by minute on random
windows around both changes of the clock, and covers midnight, weekdays, zones, pauses, overrides
and running work. The zone is made by the test itself.
