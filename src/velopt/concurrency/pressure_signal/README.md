# Pressure signal

`concurrency.pressure_signal`

## Problem

A limiter, a scaler or an alarm needs to know when there is too much work. The usual signal is the
use of the processor. But a processor that is busy all the time may be just right for the work,
and one that is mostly idle may belong to a machine where every task waits for the disk or for
memory. The percentage cannot tell the difference.

## When to use it

- Something has to be reduced or refused when the machine is overloaded.
- The work waits for other things than the processor too: disk, memory, locks, other services.
- It runs through a queue of your own, or on Linux, or both.

## Approach

Measure waiting. Linux counts the share of time in which at least one task waited for a resource
(pressure stall information). Your own queue shows it as well: if even the luckiest entry of the
last seconds waited longer than usual, the queue does not get empty any more.

## Baseline implementation

[baseline.py](baseline.py) compares the use of the processor with a threshold.

## Optimized implementation

[optimized.py](optimized.py):

1. `read_pressure(resource)` reads `/proc/pressure/cpu`, `io` or `memory` and returns the share for
   the last ten seconds, or `None` where the system does not have it.
2. `waited(seconds)` takes in the waiting time of each entry of your queue. Only the shortest one
   of each window is kept. A burst makes some entries wait; a queue that is too long makes all of
   them wait.
3. That shortest time is compared with the shortest one of the last `remember` windows, not with
   a fixed number. So the normal delay of your queue does not count as pressure.
4. `check()` divides each known signal by its limit; the largest is the `strain`. A signal that is
   missing takes no part. If none is known, the answer is "not known".
5. `react` is true once in each window. The averages need that long to show what a reaction did,
   and reacting to the old numbers again would go too far.

## Usage

```python
import time

from velopt.concurrency import WaitPressure

pressure = WaitPressure(stalled=0.3, extra_wait=0.1, window=10.0)

put_at = time.monotonic()  # when an entry is put into your queue
pressure.waited(time.monotonic() - put_at)  # when it is taken out

reading = pressure.check()
if reading.react:
    print("start less work")
print("pressed:", reading.pressed, reading.stalls)  # None: not known here, or not yet
```

`reading.strain` goes from 0 to 1 and above, and fits as the `pressure` of
`concurrency.yield_to_foreground`.

## Benchmark

```bash
velopt bench concurrency.pressure_signal --quick
```

A simulated day with four situations. Both signals must agree when the machine is clearly idle and
clearly overloaded. `false_alarms` and `missed` come from the other two, and `reactions` counts how
often somebody would have acted.

## Time complexity

O(1) for each entry. O(`remember`) and one small file for each resource for each check.

## Space complexity

O(`remember`) numbers.

## Trade-offs

- It notices overload after one window, not at once. As a guard against sudden floods use a limit,
  and this signal to adjust it.
- For work that is limited by the processor alone, on a machine that has nothing else to do, the
  use of the processor says nearly the same.
- The averages of the system are about the whole machine, or the container, and not only about your
  process.

## Limitations

- `/proc/pressure` exists on Linux only, and can be switched off there. Elsewhere the queue is the
  only signal.
- The queue is judged after two windows with entries. A queue that is overloaded for longer than
  `remember` windows begins to look normal.
- If nothing was taken out during the last window, the queue is "not known". A queue that stands
  still completely needs a different alarm.
- `None` is neutral: it neither raises nor lowers anything. `pressed` is then `None`, which is
  false in an `if`.
- An error of your own `read` function is raised by `check`.
- `ValueError` for limits that make no sense, and from `parse_pressure` for a text in another
  format.
- Thread-safe. `check` reads files; from an event loop that is a very short pause.

## Tests

`tests/concurrency/pressure_signal` covers the file format, missing and broken files, bursts
against standing queues, missing signals, one reaction in each window, pauses, and many threads.
