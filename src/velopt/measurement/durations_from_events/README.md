# Durations from events

`measurement.durations_from_events`

## Problem

A timer remembers the start in memory and computes the duration at the end. If the process is restarted
in between, the start is gone. If another process ends the work, it has never seen the start. The jobs
that take longest are the ones most likely to live through a restart, so the statistics lose just these.

## When to use it

- Work takes longer than processes live, or passes from one process to the next.
- Start and end are stored anyway: in a job table, an event log, a message stream.
- You must also know what has not ended, and for how long.

## Approach

Store the moments, not the durations. Read them in order, remember each start until its end comes, and
give a name to everything that does not fit.

## Baseline implementation

[baseline.py](baseline.py) is a timer in memory. A new process begins with an empty one.

## Optimized implementation

[optimized.py](optimized.py) reads the events once and yields one span after the other:

| Outcome | What happened |
|---|---|
| `done` | an end after its start |
| `backwards` | the end is earlier than the start; `seconds` is negative |
| `open` | no end so far; `seconds` is the age |
| `restarted` | a second start before the end; the first attempt has no duration |
| `unstarted` | an end without a start, or a second end |
| `duplicate` | the same start was stored twice |
| `dropped` | more than `max_open` were open, and this was the oldest |

Each start leads to exactly one span, and so does each end, so nothing disappears.

## Usage

```python
from collections import Counter

from velopt.measurement import pair_events

events = [  # key, "start" or "end", seconds; from a table, in the order of its numbers
    (("job 1",), "start", 10.0),
    (("job 1", "parse"), "start", 11.0),
    (("job 1", "parse"), "end", 14.0),
    (("job 2",), "start", 15.0),
    (("job 1",), "end", 20.0),
]
spans = list(pair_events(events, now=75.0))
for span in spans:
    print(span.key, span.outcome, span.seconds)
print(Counter(span.outcome for span in spans))
```

Keys that are tuples describe parts of a whole. Each is paired for itself: a part that has not ended stays
open when the whole has.

## Benchmark

```bash
velopt bench measurement.durations_from_events --quick
```

Jobs run while the process is restarted now and then; some never end. `lost` counts jobs about which a way
of measuring knows nothing at the end.

## Time complexity

O(1) for each event.

## Space complexity

O(open spans), at most `max_open`. Spans are handed out as they are found.

## Trade-offs

- For work that starts and ends in one process, a timer is simpler, and its monotonic clock is better: it
  cannot step back.
- Wall clocks of different machines differ by some milliseconds or more. Do not measure short work this way.
- Looking at the whole log for each report gets slow. Store finished spans, and go on from the last event.

## Limitations

- The order of the events counts, not their times: an end that was stored before its start is `unstarted`,
  and its start stays `open`. Sort merged logs by a common number first.
- A clock that steps *forward* between start and end makes a duration too long, and that is not visible.
- Without `now`, ages are measured up to the latest event, and are too small if the log has gone quiet.
- After an end the key is forgotten, so a second end looks like one without a start.
- `ValueError` for another kind than `start` or `end`, a time that is not a number, or `max_open` below 1.
- A generator: read it from one thread. It keeps no global state.

## Tests

`tests/measurement/durations_from_events` covers each outcome, nested keys, the limit of open spans, a
source that is read step by step, and random histories compared with a slow search through the whole log.
