# Observer cost

`measurement.observer_cost`

## Problem

Timers, log lines, traces and counters are added to find out where the time goes. They take time
themselves, and the figures contain both. In small functions that are called often, the instrument
can be the larger part, and the "slow function" is slow because it is watched.

## When to use it

- Before you leave an instrument switched on in a hot path.
- When an instrumented figure and an uninstrumented one do not match.
- To compare two instruments, or two ways to switch one off.

## Approach

Time the same work with and without the instrument, in turns, and time an empty call in the same
loop. The difference of the first two is the instrument. The last one is what the timing adds, and
is taken off the work.

## Baseline implementation

[baseline.py](baseline.py) times the instrumented code and reports that.

## Optimized implementation

[optimized.py](optimized.py):

1. Finds the number of loops that makes one sample long enough, and uses it for all three calls.
2. Runs plain, observed, empty, empty, observed, plain, again and again, so that a machine that gets
   slower hits all of them alike.
3. The cost is the median difference between neighbouring samples.
4. `clear` is true only when the instrumented call was slower in every pair.

## Usage

```python
from velopt.measurement import measure_observer

calls = {"count": 0}


def work():
    return sum(range(500))


def counted_work():
    calls["count"] += 1
    return sum(range(500))


found = measure_observer(work, counted_work, rounds=5)
print("work:", found.plain, "s, instrument:", found.cost, "s, clear:", found.clear)
```

## Benchmark

```bash
velopt bench measurement.observer_cost --quick
```

The costs are simulated, so the instrument's part is known. Both variants must agree about the whole
instrumented call. `instrument_error_pct` is the distance to the known cost of the instrument.

## Time complexity

About 6 × `rounds` samples of `sample_seconds`, or of one call if that is longer.

## Space complexity

O(rounds).

## Trade-offs

- Work that takes seconds needs no such care: time it twice.
- The result holds for this load. An instrument that waits for a lock costs more when many threads
  use it.
- For work whose time varies a lot, more rounds are needed than for a steady one.

## Limitations

- Only time in the calling thread is seen. What the instrument does later, in another thread or
  when it writes to a disk, is not.
- A comparison of two versions that both carry the instrument cannot show what it costs: that cost
  is in both figures. Measure with and without it, as here.
- Both functions must do the same work at every call; a cache that fills makes the first one pay.
- A cost below the noise can come out negative; then `clear` is false.
- `share` is `None` when the work takes no longer than an empty call.
- `ValueError` for fewer than three rounds, a sample length that is not positive, or the same
  function given twice. Exceptions of either function pass through.

## Tests

`tests/measurement/observer_cost` uses a clock that moves by known costs: the artificial cost is
recovered exactly, also when the machine becomes slower, and the order of calls, the number of loops
and wrong arguments are checked.
