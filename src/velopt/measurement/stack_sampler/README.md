# Stack sampler

`measurement.stack_sampler`

## Problem

A program is busy, and people guess where. They put timers around the three functions they suspect.
The timers show a tenth of the time, and nothing says where the rest is.

## When to use it

- A running program uses processor time and nobody knows for what.
- It has several threads, or cannot be restarted under a profiler.
- Slowing it down by a tracing profiler would change what is measured.

## Approach

Look at the stacks of all threads many times a second from a thread of its own. The share of looks
in which a function is found is about its share of the time. Leave out threads that wait.

## Baseline implementation

[baseline.py](baseline.py) measures the functions somebody has wrapped.

## Optimized implementation

[optimized.py](optimized.py), the class `StackSampler`:

1. A thread wakes up in irregular steps and asks the interpreter for the frames of all threads.
2. Its own stack is left out. A stack whose innermost function is a known place to wait counts as
   idle.
3. The innermost function gets a sample of its own; every function on the stack gets an inclusive
   one. A function that calls itself counts once per stack.
4. Only counters are kept, for a limited number of functions; the rest is added up as
   `(other functions)`.
5. `report()` turns the counters into shares of the busy samples.

## Usage

```python
from velopt.measurement import StackSampler


def expensive(size):
    return sum(n * n % 7 for n in range(size))


def job():
    return [expensive(20_000) for _ in range(40)]


with StackSampler(interval=0.002) as sampler:
    job()

report = sampler.report()
print("busy samples:", report.busy, "idle:", report.idle)
for share in report.functions[:3]:
    print(f"{share.own:.0%} own, {share.inclusive:.0%} with calls: {share.name}")
```

| Argument | Meaning |
|---|---|
| `interval` | average pause between two looks, in seconds |
| `depth` | how many calls of a stack are read, from the innermost one |
| `max_functions` | how many functions are kept apart |
| `waiting` | decides from the innermost frame whether a thread only waits |

## Benchmark

```bash
velopt bench measurement.stack_sampler --quick
```

A job whose expensive function has no timer. Both variants must produce the same answers;
`expensive_function_named` shows which of them found it.

## Time complexity

O(threads × depth) for each look, and nothing in between. The measured code is not changed.

## Space complexity

O(`max_functions`), however long it runs.

## Trade-offs

- Shares are estimates. A function with a few samples may have had luck; look longer before you
  compare small shares.
- Each look needs the interpreter lock for a moment. A shorter interval costs more and disturbs
  more; `measurement.observer_cost` tells how much.
- To find out why an event loop stands still, `measurement.stall_sampler` looks only when it does.
- A deterministic profiler counts calls exactly. Use one when the program can bear it.

## Limitations

- **Time in C code belongs to the Python function that called it.** A thread that sleeps, waits for
  a lock or reads from a driver in C directly from your function looks busy there. Give your own
  `waiting` function for such places.
- While C code holds the interpreter lock, no look is taken; the time before and after it gets the
  samples.
- Only this process and only Python threads. `sys._current_frames` is specific to CPython.
- Shares are of stacks at work, not of processors: two busy threads that take turns count twice.
- `RuntimeError` when started twice, `ValueError` for impossible arguments. `stop` waits for the
  thread to end and may be repeated.

## Tests

`tests/measurement/stack_sampler` injects made-up stacks for shares, recursion, limits, waiting and
the own thread, and checks a real run, its end and its restart without any demand on speed.
