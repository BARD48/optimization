# Replay requests in their real order

`measurement.trace_replay`

## Problem

A load test sends fifty sample requests in random order, over and over. After the first second every
cache is full and nearly every request is a hit. In real use there are thousands of different keys,
and hits come from questions that are repeated soon after each other. The test promises a hit rate
nobody will ever see.

## When to use it

- The system under test has caches, pools or connections that profit from repeats.
- You choose the size or the lifetime of a cache.
- A recorded log is at hand, or you know roughly how many keys and people there are.

## Approach

Send the requests of a trace in the order of time, with their gaps and with all their different
keys. Measure the variety of the trace, so that a generated one can be compared with real use.

## Baseline implementation

[baseline.py](baseline.py) picks from the first fifty requests at random and does not pause.

## Optimized implementation

[optimized.py](optimized.py):

- `replay_trace` starts every request at its time, whether or not earlier ones are answered. `speed`
  shortens all gaps. The report holds failures, the worst delay, and the variety of what was sent.
- `key_space` counts identities, different keys, the share of repeats and the median distance
  between two uses of a key.
- `generate_trace` makes a trace with exactly the stated number of keys and identities, a stated
  skew of popularity, and a stated share of repeats that come soon.

## Usage

```python
import asyncio

from velopt.measurement import generate_trace, key_space, replay_trace

trace = generate_trace(300, keys=200, identities=40, rate=50, skew=0.8, locality=0.3)
print(key_space(trace))

cache = {}


async def send(request):
    if request.key not in cache:
        await asyncio.sleep(0.001)  # the real work
        cache[request.key] = "answer"


report = asyncio.run(replay_trace(trace, send, speed=100))
print(report.space == key_space(trace), report.errors, report.latest_start < 5)
```

For a recorded trace, make a `TracedRequest(at, identity, key)` for each line of the log, in the
order of time.

| Argument of `replay_trace` | Meaning |
|---|---|
| `speed` | 1 for real time, 10 for ten times as fast |
| `max_in_flight` | limit for open requests, to protect the sender |
| `clock`, `sleep` | replace them to test without waiting |

## Benchmark

```bash
velopt bench measurement.trace_replay --quick
```

A cache with limited room and lifetime is tested with three kinds of load, in made-up time.
`wrong_by_points` is the distance of the hit share found from that of the real trace. Replaying
takes longer than the shuffled loop; the gain is the right answer.

## Time complexity

O(n) for a replay and for `key_space`; O(n log k) for generating n requests with k keys.

## Space complexity

O(n) for the trace, plus the open requests.

## Trade-offs

- A replay at real speed takes as long as the recording. A higher `speed` keeps order and repeats,
  but entries that expire after a fixed time then live for more requests than in reality.
- A recording shows the past. For growth, generate a trace with more keys and people.
- For steady load at a given rate, use `measurement.open_loop`; to see at which share of repeats a
  cache begins to pay, use `measurement.repeat_share_sweep`.

## Limitations

- **Recorded identities and keys can be personal data.** Replace them by numbers before the trace
  leaves the production system. The replay needs only to know which ones are equal.
- Generated traces have no daily rhythm, no bursts and no link between a person and their keys.
- `locality` changes only repeats, so the numbers of keys and identities stay exact.
- The start of a trace meets an empty cache. For the steady state, leave out the first part.
- The events of one trace run in one event loop. Look at `latest_start`: if it is large, the sender
  is too slow for this speed.
- Errors of the process, such as `KeyboardInterrupt`, are not counted but passed on.

## Tests

`tests/measurement/trace_replay` checks order and gaps with a made-up clock, failures, cancellation,
the limit of open requests, exact numbers of keys and identities, skew, locality, wrong arguments,
and that only the replay finds the true hit share of a cache.
