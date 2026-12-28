# Attribution of idle use

`measurement.idle_attribution`

## Problem

Nobody uses the system at night, and it still keeps a processor busy. The total is known. Whether it
is the monitoring, a polling worker, the health check or something nobody thought of is not, and so
the discussion goes round in circles.

## When to use it

- A system without load uses a noticeable share of its resources.
- There are counters for each process, container, role or tenant.
- Timers are suspected: health checks, metrics that are collected, polling.

## Approach

Read all counters at both ends of an idle window. Price each periodic job by running it many times,
and take off what calling an empty one costs. Compare the sum of the parts with the total and state
the difference.

## Baseline implementation

[baseline.py](baseline.py) reads the total twice.

## Optimized implementation

[optimized.py](optimized.py), the function `attribute_idle`:

1. Reads one counter for each owner and the total, waits, and reads them again.
2. A counter that is lower at the end started over: what it shows now counts, and it is named in
   `resets`.
3. Runs each `PeriodicProbe` many times, takes off as many runs of `empty`, and divides by the time
   between two runs in real life.
4. A probe with an `owner` is part of that owner's figure; `rest_of(owner)` shows what is left. A
   probe without one is a part of its own.
5. `unexplained` is the total minus all parts, positive or negative.

## Usage

```python
import time

from velopt.measurement import PeriodicProbe, attribute_idle

started = time.monotonic()
extra = 0.0  # processor seconds caused by the calls below


def counters():
    age = time.monotonic() - started
    return {"web": 0.03 * age, "worker": 0.01 * age}


def total():
    return sum(counters().values()) + 0.002 * (time.monotonic() - started) + extra


def health_check():
    global extra
    extra += 0.05


found = attribute_idle(
    counters,
    total,
    window=0.1,
    probes={"health check": PeriodicProbe(health_check, every=5, owner="web")},
)
print({name: round(rate, 3) for name, rate in found.owners.items()})
print("health check:", round(found.probes["health check"], 3))
print("web without it:", round(found.rest_of("web"), 3))
print("unexplained:", round(found.unexplained, 3))
```

## Benchmark

```bash
velopt bench measurement.idle_attribution --quick
```

Idle systems in made-up time with known causes. Both variants must find the same total;
`explained_pct` is the share of it that got a name.

## Time complexity

One window, two readings, and `repeats` runs of each probe and of the empty one.

## Space complexity

O(owners).

## Trade-offs

- The window has to be long against the slowest timer. A job that runs once an hour is seen in one
  window of a minute out of sixty.
- Pricing the probes puts load on the system. Do it when that harms nobody.
- With a single owner the total says the same.

## Limitations

- **The system must be idle**, except for what it does by itself. Requests of others end up in the
  counters.
- A probe that runs many times in a row can be cheaper than one every few seconds, because caches
  stay warm. Its price is then too low.
- Counters of different owners must not overlap. If they do, `unexplained` becomes negative.
- After a reset the use before it is lost; the figure is a lower bound. Owners that were gone at the
  end are named in `gone`, and their use is in `unexplained`.
- `ValueError` for a total that goes backwards, for unknown owners and for impossible limits. Errors
  of the functions are passed on.
- It sleeps in the calling thread for the whole window.

## Tests

`tests/measurement/idle_attribution` uses made-up time and known causes, and covers resets, new and
vanished owners, probes with and without an owner, overlap, and wrong arguments.
