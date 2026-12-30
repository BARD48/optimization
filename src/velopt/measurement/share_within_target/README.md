# Share within a target

`measurement.share_within_target`

## Problem

A dashboard shows the 95th percentile of successful requests. When a service gets so slow that
requests run into a time limit, these requests are errors, not durations, and disappear from the
percentile. The figure improves while the users have a bad day.

## When to use it

- Requests can fail, time out or be refused, above all under load.
- Two versions or two days are compared, and they do not fail equally often.
- There is a time after which an answer is no longer worth much.

## Approach

Fix a target time first. Count the requests that were answered within it, and divide by all
requests that were sent. Add an interval, so that a share from fifty requests is not read like one
from fifty thousand.

## Baseline implementation

[baseline.py](baseline.py) leaves failed requests out, for a share and for a percentile.

## Optimized implementation

[optimized.py](optimized.py):

1. Takes one entry for each request sent; `None` stands for failed, refused or never finished.
2. Divides the number within the target by the number of all entries.
3. Adds Wilson's score interval, which stays between 0 and 1 and works for small numbers.
4. `meets(goal)` answers `True` or `False` only if the whole interval is on one side of the goal,
   otherwise `None`.

## Usage

```python
from velopt.measurement import share_within

seconds = [0.2, 0.4, None, 0.3, 2.5, 0.6, 0.2, None, 0.5, 0.9]  # None: failed
result = share_within(seconds, target=1.0)
print(f"{result.within} of {result.total}, {result.share:.0%}")
print(f"true share between {result.low:.0%} and {result.high:.0%}")
print("at least 95 %?", result.meets(0.95))
print(share_within([], target=1.0))  # None: no requests, no share
```

| Field | Meaning |
|---|---|
| `within`, `total`, `failed` | in time, all, and without a duration |
| `share` | `within / total` |
| `low`, `high` | the interval for the given `confidence`, 0.95 by default |

## Benchmark

```bash
velopt bench measurement.share_within_target --quick
```

One list of requests is judged twice: waited for to the end, and with a time limit that makes the
slow ones fail. The requests in time are the same, so an honest figure is the same for both.
`waited_for_pct` and `cut_off_pct` show whether it is.

## Time complexity

O(n), one pass over any iterable.

## Space complexity

O(1).

## Trade-offs

- One number for one target says nothing about how slow the slow ones are. Keep a histogram, such
  as `measurement.mergeable_histogram`, next to it.
- The target must be chosen beforehand and stay the same, or results cannot be compared.
- Without any failure it orders services as a percentile does.

## Limitations

- **Every request that was sent must be in the list.** Requests that a client gave up before
  sending are invisible; see `measurement.open_loop`.
- The interval assumes that requests are independent. Failures that come in bursts make the true
  uncertainty larger.
- An empty list gives `None`, not 0 or 1.
- `ValueError` for a negative duration, `nan`, a target that is not above 0 or infinite, or a
  confidence outside 0 to 1. A duration of infinity counts as failed.
- A pure function; safe for threads.

## Tests

`tests/measurement/share_within_target` compares the interval with a direct solution of its
equation and with how often it encloses the truth, and covers failures, the exact target, empty
and extreme lists, and wrong values.
