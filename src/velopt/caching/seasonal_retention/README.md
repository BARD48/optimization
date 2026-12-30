# Seasonal retention

`caching.seasonal_retention`

## Problem

Some things are used at the same hour of each day or on the same day of each week. A store that
keeps what was used last has always just given them up when they are needed again, and a worth that
fades with time forgets them as well.

## When to use it

- The requests follow the clock or the calendar: reports, timetables, menus, daily jobs.
- The store is too small to hold everything for a whole period, and making a value is expensive.
- The store is tidied up now and then, not at every request.

## Approach

Count for each item in which part of the period it is used. When something must go, add to the
fading worth of each item how near its usual time is.

## Baseline implementation

[baseline.py](baseline.py) ranks the items by a worth that halves after a fixed time without use.

## Optimized implementation

[optimized.py](optimized.py):

1. Each item has one byte for each part of the period, for example 24 for the hours of a day.
2. `priority` weighs each counted use by how soon its part of the period comes. From the sum it
   takes away the lowest value the item has at any time. So it is 0 just after the usual time and
   rises evenly until that time is there again. For an item that is used evenly it is always 0.
3. Two uses are added in the division. One single use is therefore not yet a habit.
4. `ranked` adds this to the fading worth. An item that is no longer used at its usual time falls
   back to nearly nothing right after it, and goes.
5. A full byte halves all counts of its item. What was true last month weighs less and less.

## Usage

```python
from velopt.caching import SeasonalCounts

hour = 8.0
counts = SeasonalCounts(24, lambda now: int(now) % 24, clock=lambda: hour)
for _ in range(5):
    counts.used("morning report")
hour = 20.0
counts.used("note")
last_used = {"morning report": 8.0, "note": 20.0}  # hours, as the clock tells them

hour = 24 + 7.0
assert counts.priority("morning report") > counts.priority("note")
assert counts.priority("unknown") == 0.0
assert counts.ranked(last_used, half_life=4.0) == ["morning report", "note"]
```

To tidy up a store, drop everything after the first `n` items of `ranked`. The default clock is
`time.time`; a `slot` for the hours of a week is then `lambda now: int(now // 3600) % 168`. Use the
local time of your users if their habits follow it.

## Benchmark

```bash
velopt bench caching.seasonal_retention --quick
```

A made-up trace over some days: pages of one particular hour, pages that are always read, and pages
that are read once. Both stores are tidied up once an hour to the same size and must return the
right values. The hits count; the time does not, because making a page costs next to nothing here.

## Time complexity

O(1) to count a use, O(s) for a priority with s parts, and O(n × (s + log n)) to rank n items.

## Space complexity

`slots` bytes and one number for each of at most `max_items` items, and the entries that hold them.

## Trade-offs

- Ranking looks at every item, and at each part of the period. It pays when a miss costs
  milliseconds, not microseconds, and when it is not done for each request.
- Without a pattern in the requests, the counts bring nothing.
- What is kept for its season takes room from what was used last. With a pattern in only a few of
  the requests, the gain is small.
- If the time of the next use is known exactly, as for a scheduled job, load the values just before
  it instead.
- Many parts tell time finely and need many uses to fill. Start with few.

## Limitations

- The pattern must have shown itself before: nothing is gained in the first period.
- An entry that no longer stands in the store cannot be kept. The counts are remembered longer than
  the values, so the habit is known when the item comes back.
- Counts live in one process and are lost with it.
- One period only: days or weeks, not both.
- The part of the period changes at once, so a use shortly before the full hour and one shortly
  after it count for different parts.
- `ValueError` for fewer than two slots, `max_items` below 1, a slot number out of range, and a
  `half_life` that is not positive. Safe for threads.

## Tests

`tests/caching/seasonal_retention` compares the priority with its definition for random counts, and
covers unknown, single and evenly used items, habits that end, the halving, the bound on items,
slots out of range and threads. It counts the hits on traces with and without a pattern.
