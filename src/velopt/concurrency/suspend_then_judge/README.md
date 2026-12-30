# Suspend first, cancel after confirmation

`concurrency.suspend_then_judge`

## Problem

A weak, early signal may mean that running output is no longer wanted: a sound while an answer is
spoken, a key pressed while results scroll. Waiting for a reliable judgement reacts late.
Cancelling on the weak signal destroys wanted work.

## When to use it

- Stopping late is noticed, and starting the output again is expensive or impossible.
- The signal is often wrong, and a slower check can tell.
- The output is pulled item by item, so it can stand still.

## Approach

On the signal, stop delivering at once and keep the exact position. Let the judge look, with a time
limit. Confirmed: cancel for good. Rejected, too late or failed: go on at the same position. If the
signal lasts, judge the longer evidence, a limited number of times.

## Baseline implementation

[baseline.py](baseline.py) goes on delivering and cancels when the judge says so.

## Optimized implementation

[optimized.py](optimized.py), `SuspendThenJudge`, for one output:

1. `signal(evidence)` suspends and starts the judge. Further calls hand in longer evidence.
2. `deliver(source)` yields the source. While suspended it yields nothing and reads nothing new.
3. Only a `True` from the judge cancels: delivery ends and the source is closed.
4. `end_signal` says that the signal has stopped; the question on it still counts, because a short
   signal can be a real one. `withdraw` says that it was a false alarm: go on at once.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.concurrency import SuspendThenJudge


async def words():
    for word in ("one", "two", "three"):
        yield word


async def meant(sound: str) -> bool:
    return sound == "stop"


async def main() -> None:
    control = SuspendThenJudge(meant, limit=0.5)
    heard = []
    async with aclosing(control.deliver(words())) as stream:
        async for word in stream:
            heard.append(word)
            control.signal("cough")
    assert heard == ["one", "two", "three"] and not control.cancelled


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.suspend_then_judge --quick
```

Outputs in virtual time, each with one signal, meant or not. Cancelling when judged, cancelling on
the signal and suspending are compared by the items delivered after a meant signal, the wanted items
lost and the time in all.

## Time complexity

O(items). Each item costs two tasks.

## Space complexity

O(1): at most one item is held and one question runs.

## Trade-offs

- Every false alarm costs a pause, up to `rounds * limit` seconds. Frequent false alarms make the
  output stutter.
- The judge is asked for every signal.
- If cancelled work is cheap to redo, cancelling at once is simpler: `concurrency.latest_only` and
  `concurrency.cancel_on_disconnect` do that.

## Limitations

- Suspension stops delivery and reading. A source that produces on its own, or a buffer behind the
  consumer (audio already queued), goes on: pause or flush that separately.
- A read that was under way and brings the end or an error during a suspension ends the matter; the
  verdict is ignored. A source that would end right after the held position is only asked after the
  verdict.
- The source is closed when the consumer next asks, not at the instant of the verdict, if the
  consumer is busy.
- Call `end_signal` when a signal stops. Without it, a signal that has used its questions stays
  ignored.
- A judge that ignores cancellation does not lengthen the pause, but delays the end of `deliver`.
- One object for one output, one event loop, one consumer. Each item is read in a task of its own.

## Tests

`tests/concurrency/suspend_then_judge` covers confirmation, rejection, lateness, failure, longer
evidence, withdrawal, verdicts after the end of the output, cancellation of the consumer and random
signals that never lose or repeat an item.
