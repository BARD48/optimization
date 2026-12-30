# Adapt the revisit interval to each page

`io.revisit_interval`

## Problem

Stored copies of many pages are refreshed at one fixed interval. Pages that never change are
fetched again and again, and those that change often are out of date most of the time.

## When to use it

- Many sources are checked for changes: pages, feeds, files, records of another system.
- They differ in how often they change, and you do not know beforehand which is which.

## Approach

Let each visit correct the interval of its page: longer when nothing changed, shorter when
something did, within limits.

## Baseline implementation

[baseline.py](baseline.py) plans every page after the same interval.

## Optimized implementation

[optimized.py](optimized.py), `RevisitPlanner`:

1. `after` multiplies the interval by `grow` or `shrink` and keeps it between `shortest` and
   `longest`. If the visit failed, the interval stays.
2. `first` spreads new pages evenly over the first interval. The place follows from a digest of
   the key, so it is the same in every process.
3. Up to `spread` of each pause is taken off, again fixed by the key, so that pages with equal
   intervals drift apart instead of coming due together.

It only calculates. `Visit` is a small frozen record for your database; the clock, the queue and
the fetching are yours.

## Usage

```python
from velopt.io import RevisitPlanner

planner = RevisitPlanner(shortest=3600, longest=30 * 86_400)
visit = planner.first("https://example.org/", now=0.0, interval=86_400)
for changed in (False, False, True):
    visit = planner.after(visit, now=visit.due, changed=changed)
    print(round(visit.interval / 3600, 1), "hours")
```

## Benchmark

```bash
velopt bench io.revisit_interval --quick
```

Pages that change often, seldom or never are visited for sixty simulated days. At the end both
variants must hold the newest version of each. Visits, the busiest hour and the share of time in
which a stored page was out of date are reported.

## Time complexity

O(1) per visit. After k visits without a change the interval has grown by `grow`^k, so an
unchanging page soon costs one visit per `longest`.

## Space complexity

One record per page.

## Trade-offs

- A page that was quiet for a long time and then changes is noticed late, up to `longest` after.
- A single change shortens the interval even if it was the only one in a year. With `grow` close
  to 1 and `shrink` far from it, the planner prefers fresh copies; the other way round, few
  visits.
- If the source can tell what changed (a feed, a sitemap with dates, a notification), use that.

## Limitations

- `changed` must mean what you care about. A page with a clock in it changes at every visit:
  compare the extracted content.
- It does not limit the visits to one server at a time; that belongs into the queue.
- The spread is lost at the shortest interval, which is never undercut.
- `ValueError` for impossible limits or factors. No state and no waiting, so it is safe for
  threads and async code.

## Tests

`tests/io/revisit_interval` covers growing, shrinking, both limits, unknown results, the even and
reproducible spread, wrong arguments, and visits and staleness in the simulation.
