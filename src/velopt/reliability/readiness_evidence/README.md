# Readiness from evidence

`reliability.readiness_evidence`

## Problem

The readiness probe asks every dependency each time. Many probers on many replicas become a load of
their own. Worse, the check waits in the same queue as the requests: when the connection pool is
full, the probe times out, the replica is taken out, and the others get its traffic and fill up too.

## When to use it

- A service with an `asyncio` event loop has a readiness endpoint and dependencies such as a
  database, a cache or another service.
- Probes come often, or from several places.

## Approach

A request that has just used the database is better evidence than any check. Record such successes. If
there is a recent one, answer from it. Otherwise run one short check and share it among all probes
that are waiting. Tell "unreachable", "slow" and "busy" apart.

## Baseline implementation

[baseline.py](baseline.py) runs all checks for every probe.

## Optimized implementation

[optimized.py](optimized.py):

1. `saw(name)` stores the time of a real success. It is cheap enough to call on every request.
2. `report()` uses that success for `max_age` seconds without any check.
3. Without evidence, one check per dependency runs with a time limit. Probes that arrive meanwhile
   wait for the same one, and its result is reused for `pause` seconds.
4. A check that raises `Saturated` means "busy", which is still ready. A time-out means "slow", which
   is ready for `grace` seconds after the last success. Any other error means "unreachable".
5. States that do not rest on a recent success are marked `stale` and carry their age.

## Usage

```python
import asyncio
from velopt.reliability import Readiness


async def ping_database():
    await asyncio.sleep(0)  # a query on a connection of its own, or Saturated if none is free


async def main():
    readiness = Readiness({"database": ping_database}, max_age=10, timeout=1)
    readiness.saw("database")  # after each successful query of a request
    report = await readiness.report()
    print(report.ready, report.dependencies["database"].state)


asyncio.run(main())
```

Run the example with `velopt demo reliability.readiness_evidence`.

## Benchmark

```bash
velopt bench reliability.readiness_evidence --quick
```

Three probers ask at the same time, again and again. Two dependencies carry traffic, the third is
sometimes down. Both variants must give the same answers. The figure to look at is `checks`.

## Time complexity

O(d) per probe for d dependencies, and at most one check per dependency and `pause`.

## Space complexity

O(d).

## Trade-offs

- **An outage is seen up to `max_age` seconds late**, because recent evidence still speaks for the
  dependency. Requests notice it at once; this only delays when traffic is moved away.
- If probes are rare and cheap and the service has one replica, asking directly is simpler.
- For a dependency that the service can do without, do not register it here at all.

## Limitations

- A check must not wait for the resource it judges. Take a connection only if one is free and
  raise `Saturated` otherwise. This class cannot find out whether you do.
- A liveness probe must not use this. Restarting a process does not repair its database.
- One event loop. `saw` may be called from any thread. A name that was not registered raises
  `KeyError`; times that make no sense raise `ValueError`.
- A cancelled probe does not disturb the others. A check that ignores its cancellation is reported
  as slow, and goes on running until it ends.

## Tests

`tests/reliability/readiness_evidence` uses an injected clock. It covers fresh and old evidence, one
check for many probes, the states and their effect on readiness, the pause between checks,
cancelled probes, stubborn checks, and that no task is left.
