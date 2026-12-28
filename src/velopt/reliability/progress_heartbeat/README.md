# Pulse from the work itself

`reliability.progress_heartbeat`

## Problem

A job is taken for dead when it has run for longer than a fixed time. A short time kills jobs that
are only large. A long time leaves a job that hangs untouched for hours. A pulse from a timer does
not help either: the timer goes on while the work next to it hangs.

## When to use it

- Jobs run in the background, and something decides when to start them again.
- The time a job needs varies widely.
- The work has steps, or waits in rounds, so that there is a place to report from.

## Approach

Report from inside the work, with two counters: one for each sign of life, one for work done.
Judge by the time since each of them last changed, not by how long the job has been running.

## Baseline implementation

[baseline.py](baseline.py) notes the start of a job and calls it dead after a fixed time.

## Optimized implementation

[optimized.py](optimized.py) has two sides that share only a small record, `Pulse`.

- `JobPulse` belongs to the worker. `advance` counts work, `alive` is for the rounds of a long wait,
  `drain` and `finish` announce a new phase. It publishes at most every few seconds, in the thread
  of the caller, and starts no thread. A failure to publish does not disturb the job.
- `PulseWatch` belongs to the watcher. No pulse for `stalled_after` seconds means `STALLED`; pulses
  without work for `slow_after` seconds mean `SLOW`. A job that is draining is judged in the same
  way, so it is not taken for dead while it finishes.
- The watcher compares counters and uses its own clock only. Clocks of the workers do not matter.
- Each start has its own `run`, so that a job that was started again is seen as new.

## Usage

```python
from velopt.reliability import JobPulse, JobState, Pulse, PulseWatch

table: dict[str, Pulse] = {}  # really: a row for each job in a shared store

# in the worker
pulse = JobPulse(lambda pulse: table.update(import_7=pulse), every=5)
for document in range(3):
    pulse.advance()  # after each piece of work

# in the watcher, every few seconds
watch = PulseWatch(stalled_after=30, slow_after=600)
state = watch.see("import_7", table.get("import_7"))
if state is JobState.STALLED:
    print("start it again")
print(state.value)
```

Run the example with `velopt demo reliability.progress_heartbeat`.

## Benchmark

```bash
velopt bench reliability.progress_heartbeat --quick
```

Short, long and hanging jobs run in simulated seconds, with a short and a long fixed timeout and
with the pulse. All must finish the short jobs and notice every job that hangs. Reported are the
living jobs that were stopped and the longest time until a hanging one was noticed.

## Time complexity

O(1) for each report and each look. One write to the store every `every` seconds for each job.

## Space complexity

One record for each job in the store, and one in the watcher until `forget` is called.

## Trade-offs

- The work has to call the pulse. A job that is one long call into foreign code cannot; give that
  call a timeout of its own, or run it in a child process.
- Writes to the store for each running job. `every` sets how many.
- `SLOW` is a hint and not a verdict. What to do about it is for a person or another rule to decide.

## Limitations

- `stalled_after` must be longer than the longest step without a report, plus several times `every`.
- Progress that is not real is not recognised: a loop that repeats the same failing step and calls
  `advance` each time looks healthy. Count only what is finished.
- A stalled job may still wake up later. Before starting it again, make sure that the old one can no
  longer write, for example with a lease or a fencing number.
- After a pause of the watcher itself, or of the whole machine, look twice before acting: the first
  look compares with a pulse from before the pause.
- `publish` runs while the job waits. Give it a short timeout.

## Tests

`tests/reliability/progress_heartbeat` checks each state and its exact limits with a clock set by
hand, restarts, draining, failures to publish, the number of writes, threads, and that hanging work
falls silent.
