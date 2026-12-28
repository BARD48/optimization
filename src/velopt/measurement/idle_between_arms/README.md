# Idle between arms

`measurement.idle_between_arms`

## Problem

A request answers quickly and leaves a job behind. The counters are read right after the last
request, and the next arm of the comparison starts. The jobs of the first arm now run during the
second one: the arm that causes much background work looks cheap, and the innocent one pays.

## When to use it

- Requests cause work that continues after the answer: queues, delayed writes, cleanups, caches.
- Arms of a comparison run one after the other on the same system.
- The system can tell how much is waiting and in progress.

## Approach

Before the first arm and after every arm, ask all queues and task lists until every one was empty
several times in a row. Read the counters only then. If it takes too long, stop and say who is busy.

## Baseline implementation

[baseline.py](baseline.py) sleeps for a fixed time.

## Optimized implementation

[optimized.py](optimized.py), `wait_until_idle` and `wait_until_idle_async`:

1. Each named probe returns how much is waiting or in progress; 0 means idle.
2. One look asks all probes. Any that is not at zero starts the count again.
3. After `checks` idle looks in a row the wait is over, and the seconds it took are returned.
4. A probe that raises counts as busy: unknown is not idle.
5. After `timeout` a `StillBusy` error carries the names and last values.

## Usage

```python
import queue
import threading

from velopt.measurement import wait_until_idle

jobs = queue.Queue()


def worker():
    while (job := jobs.get()) is not None:
        job()
        jobs.task_done()


thread = threading.Thread(target=worker)
thread.start()

for arm in ("old", "new"):
    for _ in range(100):
        jobs.put(lambda: sum(range(1000)))  # what a request leaves behind
    # unfinished_tasks counts waiting jobs and the one in progress
    wait_until_idle({"jobs": lambda: jobs.unfinished_tasks}, interval=0.005)
    print(arm, "is over, now read the counters")

jobs.put(None)
thread.join()
```

## Benchmark

```bash
velopt bench measurement.idle_between_arms --quick
```

Arms with light and heavy background work on a made-up service, in made-up time. Both variants send
the same requests; `work_in_wrong_arm_pct` is the share of work charged to an arm that did not cause
it.

## Time complexity

One call of every probe per look; at least `checks` looks.

## Space complexity

O(probes).

## Trade-offs

- The wait adds `(checks - 1) * interval` even to an idle system.
- The measured system does more work for its probes. Ask cheap ones, and not too often.
- If the background work is what you want to know the cost of, see
  `measurement.deferred_work_window`.

## Limitations

- **Probes must count work in progress, not only work that waits.** A queue is empty while its last
  job still runs.
- Work that starts on a timer much later, such as a nightly cleanup, is not seen by any probe.
- Nothing stops new work from outside. Keep other clients away during the comparison.
- `ValueError` without probes and for impossible limits; `StillBusy` is a `TimeoutError`.
- The async version may be cancelled. The other one blocks its thread; in an event loop it would
  keep the very tasks from finishing that it waits for.
- `timeout` is checked between looks. A probe that hangs is not interrupted.

## Tests

`tests/measurement/idle_between_arms` uses a made-up clock for work that comes back, hand-overs
between queues, failing probes, time limits and their names, and real tasks for cancellation.
