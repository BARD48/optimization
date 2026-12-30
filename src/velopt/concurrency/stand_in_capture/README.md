# A light stand-in until the heavy part is ready

`concurrency.stand_in_capture`

## Problem

Input arrives while a heavy processor, such as a model or an index, is still loading. It is lost,
refused or makes the caller wait.

## When to use it

- Loading takes long compared with the pauses between units.
- There is a light way to process a unit whose result is of use, if rougher.
- Each unit is complete in itself, so two processors can share the sequence.

## Approach

The light path accepts units from the start. When the heavy part is ready, the unit in progress is
finished by the path that began it, waiting units go to the heavy one in order, and later units go
straight there.

## Baseline implementation

[baseline.py](baseline.py) keeps the units until loading is done.

## Optimized implementation

[optimized.py](optimized.py), `StandInCapture`:

1. `start` begins `load()`, which returns the heavy handler.
2. `put` adds a unit to a bounded buffer and returns a future.
3. One worker takes units in order and asks at each one which path is there now.
4. A failed load is kept in `load_error` and logged; the light path goes on.
5. `aclose` processes what waits and stops loading.

## Usage

```python
import asyncio

from velopt.concurrency import StandInCapture


async def rough(text: str) -> str:
    return text.lower()


async def load():
    await asyncio.sleep(0.05)

    async def good(text: str) -> str:
        return text.capitalize()

    return good


async def main() -> None:
    async with StandInCapture(rough, load) as capture:
        first = await capture.put("HELLO")
        assert (first.value, first.heavy) == ("hello", False)
        await asyncio.sleep(0.1)
        assert (await capture.put("HELLO")).value == "Hello"


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.stand_in_capture --quick
```

Units arrive in virtual time while loading goes on. Waiting for it and standing in are compared by
the time to the first result, the mean wait and the number of light results. One data set loads at
once, where the stand-in does not pay.

## Time complexity

O(1) for each unit beside its processing.

## Space complexity

At most `capacity` waiting units and the one in progress.

## Trade-offs

- Early units get the rougher result and are not processed again.
- A light path slower than the heavy one can delay: a unit it has started is finished by it even if
  the heavy part is ready a moment later.
- Loading and the light path compete for the processor.
- If nothing needs a result before loading ends, buffering alone is simpler. To hold traffic back
  until the process is warm, see `reliability.warmup_before_ready`.

## Limitations

- Exactly once holds within the process. A unit whose handler failed is not tried again, also not by
  the other path.
- `drop_oldest` gives up units by design, and says so through their futures.
- There is one worker: units are not processed side by side.
- Loading is not repeated and has no time limit of its own; give it one inside `load`.
- One event loop; not thread-safe.

## Tests

`tests/concurrency/stand_in_capture` covers the hand-over, random arrival and load times, a failed
load, both policies for a full buffer, failing units and closing, also a cancelled one.
