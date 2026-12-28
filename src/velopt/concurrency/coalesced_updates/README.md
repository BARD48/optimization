# Coalesced updates

`concurrency.coalesced_updates`

## Problem

Every event redraws a view, sends a message or refreshes a cache. Events come in bursts, and all
deliveries but the last of a burst show a state that is already out of date.

## When to use it

- Only the latest state matters, not each change: progress, counters, cursors, a status message.
- A delivery costs something: drawing, a request, a limit on how often you may send.
- The receiver must end up with the final state.

## Approach

Keep one slot for the latest state. A delivery takes what is in the slot, and between two of them
some time must pass.

## Baseline implementation

[baseline.py](baseline.py) delivers every update, in order.

## Optimized implementation

[optimized.py](optimized.py):

1. `update(state)` overwrites the slot and returns at once. If no task is running, it starts one.
2. The task waits until `interval` seconds have passed since the last delivery began, takes the
   slot's content at that moment, and delivers it.
3. If the slot was filled again meanwhile, it goes round once more; otherwise the task ends.
4. An error goes to `on_error`. The next update is delivered as usual.
5. `aclose`, or leaving `async with`, waits until the last state has been delivered.

## Usage

```python
import asyncio

from velopt.concurrency import Coalescer


async def draw(percent):
    print(f"{percent} %")


async def main():
    async with Coalescer(draw, interval=0.02) as view:
        for percent in range(0, 101, 5):
            view.update(percent)
            await asyncio.sleep(0.002)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `deliver` | async function that takes a state |
| `interval` | seconds from the start of one delivery to the next; 0 only merges what arrives during a delivery |
| `on_error` | called with the exception; default: this module's logger |
| `clock`, `sleep` | for tests |

## Benchmark

```bash
velopt bench concurrency.coalesced_updates --quick
```

A progress view is drawn for every event or ten times in a simulated second. It must end with the
same content. `drawn` counts the deliveries.

## Time complexity

O(1) for each update. Deliveries: at most one for each interval instead of one for each update.

## Space complexity

O(1): one pending state.

## Trade-offs

- An update may be shown up to `interval` seconds late.
- If updates are rarer than the interval, every one is delivered and nothing is saved.
- States in between are lost by design. If each event counts, as in a log or a payment, do not use
  it.

## Limitations

- `state` is delivered later. Pass a copy or something that does not change, or the receiver sees
  a later content than the one you noted.
- A failed delivery is not repeated. The next update brings a newer state anyway; only an error of
  the very last one leaves the receiver behind, and `on_error` hears of it.
- Closing can take up to `interval` seconds plus the last delivery. If the closing itself is
  cancelled, the last state is not delivered.
- `update` after closing raises `RuntimeError`; a negative interval raises `ValueError`.
- For one event loop. From another thread use `loop.call_soon_threadsafe(view.update, state)`.

## Tests

`tests/concurrency/coalesced_updates` checks random bursts for the interval and the last state,
slow and failing deliveries, updates during a delivery, closing and cancelled closing.
