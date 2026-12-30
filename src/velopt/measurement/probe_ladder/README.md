# A ladder of probes for a remote call

`measurement.probe_ladder`

## Problem

A call to a service outside is slow. It could be the network, the front end of the service, the work
on the input, the output or a queue. One timing of the whole call says none of this, and the remedy
differs for each.

## When to use it

- A language model, a search service, an image or document service answers slowly and you cannot
  see inside it.
- Before asking for more capacity, or before changing what you send.
- The service can be called a bounded number of extra times for the diagnosis.

## Approach

Time probes of which each adds one stage: connect; a request that does no work; the smallest real
work; a realistic call, timed to its first and last output. The difference of neighbouring steps is
what the added stage costs. Then repeat the realistic call several at once: if the first output
comes later, calls queue; if the output flows more slowly, they share.

## Baseline implementation

[baseline.py](baseline.py) times all calls of one kind, then all of the next, and subtracts the
medians.

## Optimized implementation

[optimized.py](optimized.py):

1. The number of calls is fixed in advance. More than `max_calls` is refused before the first call.
2. In each round every rung runs once, and every parallel level once, in a shuffled order. Slow
   drift then falls on all steps alike.
3. A step is the difference of the median times to first output of two neighbouring rungs, and
   `output` the time from first to last.
4. The interval comes from resampling the rounds, both rungs of a step together.
5. An estimate whose interval reaches zero is reported as not separable, never as a negative time.
6. Refusals (`ProbeRefused`) and errors are counted and not timed.
7. For each level the mean of the calls of a round is taken, then the median over rounds, so that
   one delayed call of four shows.

## Usage

```python
import asyncio

from velopt.measurement import Rung, climb_ladder, planned_calls


async def connect(first_output):
    await asyncio.sleep(0.002)  # open a connection and close it


async def smallest(first_output):
    await asyncio.sleep(0.002)
    await asyncio.sleep(0.005)  # one short input
    first_output()
    await asyncio.sleep(0.02)  # the rest of the answer


rungs = [Rung("connect", connect), Rung("smallest work", smallest)]
print(planned_calls(len(rungs), rounds=5, parallel=(1, 2)))
report = asyncio.run(climb_ladder(rungs, rounds=5, parallel=(2,), max_calls=30))
for step in report.steps:
    print(step)
```

Give each probe its own connection and call the service directly. A probe that reuses a connection
skips the first stage, and the next difference comes out as not separable.

## Benchmark

```bash
velopt bench measurement.probe_ladder --quick
```

A simulated service with known delays, on a simulated clock. Without drift both ways find them
(`worst_step_error_pct`), and the ladder has no advantage. With drift, blocks charge the later rungs
for the passing of time, which spoils the small steps most. The ladder spreads drift over all steps;
it does not remove it.

## Time complexity

`rounds × (rungs + sum of the levels above one)` calls, one job at a time, plus
O(steps × resamples × rounds) for the intervals.

## Space complexity

O(steps × rounds).

## Trade-offs

- It costs calls, and a service may charge for them. Keep the realistic call realistic and the
  rounds few.
- Against your own service, spans inside it say more; see
  [stage_times](../stage_times/README.md). For the timing of one stream, see
  [stream_timing](../stream_timing/README.md).
- To find a limit on calls, see [limit_probe](../limit_probe/README.md); to choose a number of
  parallel calls, see [limit_knee](../limit_knee/README.md).

## Limitations

- Differences of medians are estimates. A stage smaller than the noise cannot be told apart.
- The ladder believes that each rung includes the one before. It cannot check this.
- A service may cache: the same input every time may be answered faster than real traffic. Vary it.
- A service that queues only above a level that was not tried shows no queue. Sharing of the input
  work makes the first output later too and reads as queueing.
- Your own limits on connections queue inside the probe and look like the service's queue.
- The interval covers the variation between rounds, not other times of day.
- `ValueError` for impossible options or a plan above `max_calls`. One event loop.

## Tests

`tests/measurement/probe_ladder` recovers known delays on a simulated clock, tells queueing from
sharing, checks interleaving under drift, stages that cannot be separated, refusals, errors, time
limits, the budget and cancellation.
