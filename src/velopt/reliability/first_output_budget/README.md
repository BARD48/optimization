# A budget until the first output

`reliability.first_output_budget`

## Problem

A producer prepares before it says anything: it plans, sorts, looks around. Usually that is short.
Sometimes it does not come to an end, and then the one large cap for time or size is used up before
the first useful output. The consumer has waited as long as possible for nothing, and all of it is
paid for.

## When to use it

- A stream has an optional phase in front of its output, which can be switched off.
- The consumer notices only what comes after that phase.
- The cap for the whole output has to be generous, because good outputs can be long.

To keep what a long preparation worked out and go on from it, see
`reliability.closed_preparation`.

## Approach

Use two budgets. A small one holds until the first useful output, a large one for everything. When
the small one is spent, close the stream at once and open it again without the optional phase.

## Baseline implementation

[baseline.py](baseline.py) has one cap for the whole stream, and tries again without the optional
phase when the cap was reached without any output.

## Optimized implementation

[optimized.py](optimized.py):

1. `useful(item)` says which item is the first that a consumer can use. Items before it are counted
   but not handed out.
2. The first attempt may use `first_seconds` and `first_size` up to that item. After it, only the
   totals count.
3. If the first budget is spent, or the stream ends without a useful item, the stream is closed, and
   `open_stream(False)` starts the second and last attempt. It may use what is left of the totals:
   there is nothing else to try, so cutting it early would gain nothing.
4. When a total is spent, `OutputCut` says which one, and whether there was useful output before.
5. The stream is closed however the reading ends.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.reliability import first_within


async def write(with_planning):
    if with_planning:
        for number in range(1000):  # it never gets to the point
            await asyncio.sleep(0.005)
            yield {"plan": number}
    for word in ("short", "and", "useful"):
        yield {"text": word}


async def main():
    items = first_within(
        write,
        lambda item: "text" in item,
        first_seconds=0.05,
        total_seconds=5,
        on_retry=lambda cut: print("again without planning:", cut),
    )
    async with aclosing(items):
        async for item in items:
            print(item["text"])


asyncio.run(main())
```

## Benchmark

```bash
velopt bench reliability.first_output_budget --quick
```

Simulated streams, some of which never leave their optional phase. Compare the mean and the longest
time to the first useful output and how many items were produced altogether.

## Time complexity

O(items), one timer for each item.

## Space complexity

O(1). Items are passed on, not kept.

## Trade-offs

- A preparation that is long for a good reason is cut too. Set the first budget well above what good
  runs need; if you do not know that, measure it first.
- What the first attempt used is lost. If most requests are cut, leave the optional phase out from
  the start.
- For a source that does not answer at all, `reliability.first_byte_fallback` goes to another one.

## Limitations

- Items before the first useful one are swallowed. If you want to show progress, do it inside of
  `open_stream`.
- The time that the consumer takes for an item counts as well.
- `size` has to be given for items without a length. It is called for every item if there is a limit
  of size.
- A stream that ignores its cancellation or takes long to close delays the second attempt.
- `OutputCut` if a total is spent or nothing useful came. Errors of the stream are raised unchanged
  and lead to no second attempt. An error while closing is dropped.
- `ValueError` for budgets that are not above 0, or a first one above its total, raised when the
  first item is asked for.
- For one event loop. No state is shared between calls.

## Tests

`tests/reliability/first_output_budget` runs in simulated time and covers both budgets of time and
size, a stream that ends without output, the single second attempt, an injected clock, errors,
consumers that leave, streams that cannot be closed, and random streams.
