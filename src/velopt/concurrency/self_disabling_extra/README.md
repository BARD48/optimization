# Self-disabling extra

`concurrency.self_disabling_extra`

## Problem

While somebody is still writing or speaking, a preview of the result is shown. The preview is made
by the same service as the result itself. On a fast machine that is pleasant. On a slow one the
previews stand in line in front of the call that matters, and the result comes later than without
them. A setting does not help much: nobody knows how fast the service is today.

## When to use it

- Something optional uses the same service as the main result: previews, suggestions, a first rough
  answer.
- The service is not equally fast everywhere: different machines, busy hours, a cold start.
- Without the extra, nothing is wrong.

## Approach

Measure the main call, which is made anyway. After a fast one extras are allowed, after a slow one
they are off for a while. The first main call always comes without.

## Baseline implementation

[baseline.py](baseline.py) offers the same calls, runs one extra at a time and never shows one after
the final value. It is always on.

## Optimized implementation

[optimized.py](optimized.py):

1. `view(target, show)` begins one result. `offer(extra)` starts an extra if the last main call to
   this target was fast, its rest is over, and no other extra is running for it.
2. `finish(main)` runs the main call, measures it, cancels an extra that still runs without
   waiting for it, and shows the result.
3. Every extra remembers which version of the result it belongs to. After an `update` or the final
   value its own value is dropped, even if it ignored its cancellation.
4. After a slow main call, extras are off for `again_after` seconds. A main call that takes long and
   then fails counts as slow; a quick failure counts as nothing.
5. An extra that fails is reported to `on_error`, and that is all.

## Usage

```python
import asyncio

from velopt.concurrency import OptionalExtra

extras = OptionalExtra(fast=1.0, again_after=60.0)


async def ask_service(text):
    await asyncio.sleep(0.005)
    return text.upper()


async def write(text):
    view = extras.view("service-a", show=print)
    for length in range(1, len(text)):
        view.offer(lambda part=text[:length]: ask_service(part))
        await asyncio.sleep(0.01)  # the next letter
    return await view.finish(lambda: ask_service(text))


async def main():
    await write("one")  # shows only the result: nothing is known about the service yet
    await write("two")  # shows previews as well
    await extras.aclose()


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.self_disabling_extra --quick
```

Simulated texts on a service that takes one call at a time and has fast and slow hours. The final
values are the same. Compare the time of the main call in the slow hours, and the number of
previews, which is the price.

## Time complexity

O(1) for each offer and each main call.

## Space complexity

O(targets), at most `max_targets`, and one task for each target.

## Trade-offs

- The first slow main call still has extras in front of it. That is how the slowness is noticed.
- If the extra has a service of its own, it cannot delay anything. Then leave it on.
- If the main call takes very different times for reasons of its own, such as the size of the input,
  its duration says little about the service.

## Limitations

- `show` runs on the event loop and must not block. If it fails for an extra, `on_error` hears of
  it; if it fails for the final value, `finish` raises the error.
- The extra is cancelled on this side. A service that goes on working on it is still busy.
- An extra that ignores its cancellation blocks later extras of its target, but never the result.
- `finish` can be called once for each view. If you give up before it, call `close`.
- `update` and `finish` raise `RuntimeError` when the view is over; `offer` returns `False`.
- Await `aclose` at the end, so that no task is left.
- `ValueError` for limits that make no sense.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/self_disabling_extra` checks when extras are allowed with a hand-made clock, that
the result never waits, that old values never replace newer ones in random order, failures,
cancellation, separate targets, and that no task is left.
