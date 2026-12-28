# Acknowledged mode switch

`reliability.mode_acknowledged`

## Problem

Before a table is changed, all processes should be read-only. The flag is written, the change
starts, and rows are still being written: one worker looks at the flag only every minute, another is
in the middle of a long job. The switch was called done when it had only been asked for.

## When to use it

- Several processes follow a mode: read-only, old and new format, a feature that is on or off.
- The next step is harmful as long as one of them is in the old mode.

## Approach

Let each process say which mode it serves, and take this together with its sign of life. The one who
switches waits until all living processes have confirmed. A process that is silent for too long
counts as dead, and must itself not go on after such a pause.

## Baseline implementation

[baseline.py](baseline.py) writes a flag that others read from time to time.

## Optimized implementation

[optimized.py](optimized.py):

1. `switch.ask(mode)` writes the wanted mode and gives the wish a number. `switch.wait(number)`
   blocks until everybody has confirmed this number, or raises `NotAcknowledged` with the names that
   are missing.
2. `switch.join(label)` enters a process. It starts with the mode that is wanted at that time.
3. The process calls `member.beat()` again and again. If the answer is another mode, it finishes its
   old work, changes, and calls `member.serve(mode)`.
4. A wish is confirmed by its number, not by the name of the mode. Otherwise a quick "there and
   back" would be confirmed by a process that is just on its way to the other mode.
5. A process without a sign of life for `lifetime` seconds is not waited for. It appears in
   `agreement.silent`.
6. `member.serving` raises `OutOfTouch` when the last report is older than half of that. A process
   that was suspended thus cannot continue in a mode that everyone else believes to be over.

## Usage

```python
from velopt.reliability import ModeSwitch, NotAcknowledged

switch = ModeSwitch(":memory:", default="read-write", lifetime=15)  # a file, for processes

# In every process, a few times within the lifetime:
member = switch.join("worker-1")


def report():
    wanted = member.beat()
    if wanted != member.serving:
        # Finish the work that belongs to the old mode here.
        member.serve(wanted)


# In the process that switches:
revision = switch.ask("read-only")
try:
    switch.wait(revision, timeout=0)
except NotAcknowledged as error:
    print("not yet:", len(error.missing), "missing")
report()
print("confirmed by", len(switch.wait(revision, timeout=30).confirmed))
print("mode:", member.serving)
switch.close()
```

If the wait fails, ask for the old mode again before you give up.

## Benchmark

```bash
velopt bench reliability.mode_acknowledged --quick
```

Simulated processes look at the mode at different times and need some time for their old work.
Compare how much is still written in the old mode after the switch was called done.

## Time complexity

One short transaction for each report, and one pass over all processes for each look while waiting.

## Space complexity

One row for each process. Rows of processes that are long gone are removed with the next wish.

## Trade-offs

- A switch takes as long as the slowest process, and at least `lifetime` seconds if one has died
  without `leave()`.
- A short `lifetime` finds dead processes sooner, but a busy process that reports late has to pause.
- If the old and the new mode can exist side by side, no wait is needed. See
  `reliability.compatible_rollout`.

## Limitations

- For processes on one machine: they share a file and a clock. If the clock is set back, dead
  processes stay longer; if it is set forward, all have to report again before they go on.
- One piece of work must end within half of the lifetime, or check `serving` again.
- Report from the thread that works, or from one that knows whether it is stuck: a report from a
  separate thread also says "alive" for a process that hangs.
- `ModeReplaced` ends the wait if somebody asks for another mode in the meantime.
- Reports raise `sqlite3.Error` if the file cannot be used. The process is then out of touch after
  half of the lifetime and has to stop.
- Thread-safe. `wait()` blocks: use a thread in an event loop.

## Tests

`tests/reliability/mode_acknowledged` uses a clock of its own for dead, suspended and late
processes, timeouts, and a change there and back. Threads and a real process check that nothing is
done in the old mode after the wait.
