# Supervised loops

`reliability.supervised_loops`

## Problem

A service starts a few background loops with `create_task`: refresh a cache, delete old files, send
a report. One day a loop meets an error nobody expected and ends. Nothing is logged, because nobody
awaits the task, and the damage shows much later. With `gather` it is the other way round: the first
error stops all loops.

## When to use it

- An `asyncio` service has loops that should run for as long as the service does.
- Their errors are mostly temporary, or at least should not hurt the other loops.

## Approach

Give every loop a task of its own that starts it again after a growing delay. Keep the state of each
loop visible. Let a separate task raise the alarm, because a loop that is dead or stuck cannot do it.

## Baseline implementation

[baseline.py](baseline.py) starts bare tasks and cancels them at the end.

## Optimized implementation

[optimized.py](optimized.py):

1. A loop that raises, or returns, is started again after `first_delay` seconds. The delay doubles
   with each failure up to `max_delay`, so even a loop that always fails at once costs little.
2. A run of at least `good_run` seconds sets the count back to zero.
3. If something the loop waited for was cancelled, `CancelledError` looks like the end of the loop.
   The supervisor asks its own task whether the cancellation was meant for it; if not, the loop is
   started again.
4. The watcher looks at all loops every `watch_every` seconds. It calls `alarm` once when a loop has
   ended several times in a row, or has not called `beat` for longer than its `silent_after`.
5. At the end of the block all loops are cancelled together and awaited.

## Usage

```python
import asyncio
from velopt.reliability import Supervisor


async def main():
    supervisor = Supervisor(first_delay=0.01, alarm=lambda name, reason: print(name, reason))
    rounds = []

    async def refresh():
        while True:
            supervisor.beat("refresh")
            rounds.append(1)
            if len(rounds) == 2:
                raise ConnectionError("a short interruption")
            await asyncio.sleep(0.005)

    supervisor.add("refresh", refresh, silent_after=30)
    async with supervisor:  # the service runs inside this block
        while len(rounds) < 5:
            await asyncio.sleep(0.005)
        print(supervisor.states()["refresh"].last_error)


asyncio.run(main())
```

Run the example with `velopt demo reliability.supervised_loops`.

## Benchmark

```bash
velopt bench reliability.supervised_loops --quick
```

Loops handle one item per simulated second, and half of them fail a few times. Whatever a bare task
handled before it ended must be handled by the supervised loop as well, in the same order. The figure
to look at is `items_handled`.

## Time complexity

O(1) per restart and O(l) per look of the watcher for l loops.

## Space complexity

O(l).

## Trade-offs

- A restart repairs temporary trouble only. A loop with a real mistake goes on failing, slowly, until
  somebody reacts to the alarm.
- If the service cannot do its work without a loop, it is better to stop the service and let it be
  restarted as a whole.
- For work that must not be lost when a loop fails, keep it in a durable queue; the supervisor
  restarts the loop, not the item it was working on.

## Limitations

- One event loop. A body that blocks the event loop also stops the watcher; check from outside, for
  example with `reliability.heartbeat_file`.
- `alarm` is a plain function on the event loop, so keep it short. If it raises, it is called again
  at the next look, and the error is shown in the state.
- A loop that ignores its cancellation is left behind after `stop_timeout` seconds.
- `ValueError` for repeated names and impossible delays, `RuntimeError` when the block is entered
  twice. Errors of loops are never raised, only shown.
- Restarts are not spread at random. If many processes fail together, add jitter in the body.

## Tests

`tests/reliability/supervised_loops` runs on a virtual clock. It checks the delays, the return to
normal after a good run, separation of loops, cancellation from inside and from outside, loops that
swallow their cancellation, alarms for failing and for silent loops, a failing alarm, and that no
task is left.
