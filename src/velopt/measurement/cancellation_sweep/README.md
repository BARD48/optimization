# Cancel at every point once

`measurement.cancellation_sweep`

## Problem

Asynchronous code loses a connection, leaves a transaction open or a counter raised only if the
cancellation arrives at one particular `await`, often inside a library. A test that cancels at one
moment meets one such point, and seldom the bad one.

## When to use it

- Code takes and gives back something around awaits, and callers are cancelled by timeouts or by
  clients that leave.
- You use a library and want to know whether it survives a cancellation at any point.
- The operation can be run many times from a fresh state, quickly.

## Approach

Run the operation as a task and cancel it after one turn of the event loop. In the next run, cancel
it after two, and so on, until it ends before the cancellation arrives. After every run ask what
must be true: resource returned and usable, no open transaction, no counter left up. Group what
fails by the place where the task was suspended.

## Baseline implementation

[baseline.py](baseline.py) cancels once, after a fixed number of turns.

## Optimized implementation

[optimized.py](optimized.py):

1. A factory builds a fresh `Trial` for each run: the operation, a check and an optional close.
2. A first run without a cancellation must pass. Otherwise nothing is swept.
3. The coroutine is wrapped from outside, so that its steps can be counted. The code under test
   needs no hooks.
4. A turn counts while something is ready to run, also in other tasks that the operation started;
   a task factory notices their steps. When all tasks wait for timers or input, the sweep stops
   turning and waits with them. The arrival of what the operation waits for counts as a turn: at it,
   the result is there and the task has not taken it yet, a point where resources are often lost.
5. At the cancellation the innermost frames of the suspended coroutine are recorded.
6. After the run, tasks that it started and left behind are reported and cancelled, then the check
   runs, under the time limit.
7. A cancellation that is swallowed or turned into another error is reported. An operation that does
   not end is cancelled again and reported, not waited for.

## Usage

```python
import asyncio

from velopt.measurement import Trial, sweep_cancellations


def make():
    free = ["connection"]

    async def operation():
        connection = free.pop()
        await asyncio.sleep(0)  # not protected
        try:
            await asyncio.sleep(0)
        finally:
            free.append(connection)

    return Trial(operation, lambda: [] if free else ["connection lost"])


report = asyncio.run(sweep_cancellations(make))
print(report.places)  # read it: where the cancellation arrived
print(report.problems)
```

In a test: `assert not report.problems`. Let the check use the resource once more, not only count
it: a connection that is back in the pool in the middle of a transaction is not usable.

## Benchmark

```bash
velopt bench measurement.cancellation_sweep --quick
```

A careful and a faulty pool are tested with one cancellation and with a sweep.
`places_found_faulty` counts the places at which the fault was seen. The work between acquire and
release grows with the data set; the fault does not.

## Time complexity

One run for each turn: O(n²) turns in total for an operation of n turns. With `cancel_again`,
O(n × m) runs for a cleanup of m turns.

## Space complexity

One short record for each run.

## Trade-offs

- It is a tool for tests. Sweep a small operation; long loops give many runs at the same place.
- A second cancellation during cleanup breaks cleanups that are not shielded. That is often accepted,
  when every caller cancels once and waits, as
  [cancel_once](../../concurrency/cancel_once/README.md) does. So `cancel_again` is off by default.
- To give back what was granted however often a caller is cancelled, see
  [shielded_acquire](../../concurrency/shielded_acquire/README.md).

## Limitations

- Only the points that this run passes through are tried. Error branches need a trial of their own.
  `places` shows what was reached.
- Turns are not the same from run to run with real input and output or with threads. Use `repeats`,
  and read the places, not the turn numbers.
- Only the operation's task is cancelled. Tasks that it starts give turns, but a cancellation is
  not tried inside them. If the loop already has a task factory, their steps after a wait are not
  noticed.
- Whether something is ready to run is read from a private queue of the standard event loop. Other
  loops fall back to a hundred quiet turns before the sweep waits.
- An arrival is told apart only when the task waits for a future. A plain `await sleep(0)` has one
  point.
- A check or an operation that blocks the event loop cannot be interrupted by the time limit.
- A task that ignores every cancellation is left behind after two time limits.
- `BaselineFailed` if the run without a cancellation fails, `CancelSweepTooLong` beyond `max_turns`,
  `ValueError` for impossible options. One event loop.

## Tests

`tests/measurement/cancellation_sweep` sweeps a faulty pool whose fault lies at one inner await and
its corrected version, counts that every await was reached, and covers swallowed cancellations,
operations that do not end, left-over tasks, the arrival point, timers, a second cancellation and a
failing baseline.
