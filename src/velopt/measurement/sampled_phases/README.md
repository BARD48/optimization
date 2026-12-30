# Sampled phases

`measurement.sampled_phases`

## Problem

To see where a call spends its time you put a timer around each of its phases. If the phases are short,
the timers become a good part of the time they measure, for every call, all day. So people take them
out again, and are blind when a question comes up.

## When to use it

- A function is called often and has several short phases.
- The figures should stay on in everyday use, not only during an investigation.
- Shares matter ("half of it is parsing"), not each single call.

## Approach

Time each call as a whole. For one call in n, time the phases too. Carry the shares found in the sample
over to the time of all calls.

## Baseline implementation

[baseline.py](baseline.py) times each phase of each call.

## Optimized implementation

[optimized.py](optimized.py):

1. `call(name)` decides at its start whether this call is sampled: the first and then each `every`-th one
   of a name, or by chance if a `seed` is given.
2. In a sampled call a context variable points to the innermost open phase, so that functions deep inside
   can add phases, in tasks and in threads started with a copy of the context too.
3. In any other call `phase(name)` finds nothing there and returns one shared object that does nothing. No
   clock is read and nothing is allocated for it.
4. A nested call without detail hides the outer one, so its phases do not count twice.
5. The report gives the share of each phase in the sampled calls, and the same share of the total time of
   all calls. The time of inner phases is taken off the outer ones.

## Usage

```python
from velopt.measurement import PhaseSampler

sampler = PhaseSampler(every=10)


def parse(text):
    with sampler.phase("parse"):
        return [int(part) for part in text.split()]


def handle(text):
    with sampler.call("handle"):
        numbers = parse(text)
        with sampler.phase("sort"):
            return sorted(numbers)


for number in range(1000):
    handle("3 1 2 " * 20)

report = sampler.report()["handle"]
print(report.calls, report.total, report.longest, "sampled:", report.sampled)
for name, phase in report.phases.items():
    print(name, f"{phase.share:.0%}", phase.estimated_total, phase.per_call)
print("outside all phases:", report.unexplained)
```

## Benchmark

```bash
velopt bench measurement.sampled_phases --quick
```

A call of twenty phases of about a microsecond is timed completely, in part, and not at all. All variants
return the same value and count all calls.

## Time complexity

O(1) for each call and for each phase; a phase outside the sample is one look at a context variable.

## Space complexity

O(names of calls × names of phases). Nothing is kept for a single call.

## Trade-offs

- If a call takes milliseconds and has five phases, timing all of them costs nothing that anybody would
  notice, and every slow call can be explained. Then use [stage_times](../stage_times/README.md).
- A rare slow phase may never be in the sample. `longest` still shows that something slow happens, not
  what.
- A small sample gives rough shares. `sampled` says how many calls they rest on.
- Even the shared object that does nothing costs a call and a `with`. In a loop of nanoseconds leave the
  phases out.

## Limitations

- With calls in a fixed pattern ("each tenth one is large") the fixed step can always hit the same kind.
  Use a `seed`, or an `every` that does not divide the pattern.
- Phases that run side by side in one call are added up, so their shares can come to more than 1.
- A phase that ends after its call is not counted.
- Names of calls and phases are kept for ever: do not build them from user input.
- `ValueError` for `every` below 1, `RuntimeError` if a call object is entered twice. Exceptions pass
  through and are counted in `errors`.
- Safe for threads and tasks. A new thread belongs to no call unless its context is copied, which
  `asyncio.to_thread` does.

## Tests

`tests/measurement/sampled_phases` counts the readings of the clock, compares estimates with the known
truth, and covers nesting, tasks, threads, exceptions, late phases and both ways of choosing.
