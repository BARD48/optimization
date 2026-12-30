# Keep a silent stream alive

`io.stream_heartbeat`

## Problem

A streamed answer pauses while the server computes. Nothing moves on the connection, and after
some time a proxy, a load balancer or the browser closes it. The user sees a broken answer
although nothing went wrong.

## When to use it

- Answers are streamed over HTTP, for example as server-sent events, and can pause for longer
  than something in between tolerates.
- The format has something the receiver ignores: a comment, a blank, an empty frame.

## Approach

Wait for the next item with a time limit. When it passes, send the ignored message and go on
waiting for **the same** item.

## Baseline implementation

[baseline.py](baseline.py) passes the items on and sends nothing in a pause.

## Optimized implementation

[optimized.py](optimized.py), `with_heartbeat`, an async generator:

1. Starts the read of the next item as a task and waits for it, at most `interval` seconds.
2. If the time passes, yields `beat` and waits again. The task is not touched. The common shortcut
   `wait_for(anext(source), interval)` cancels the read, which ends an async generator for good.
3. When the item is there, yields it as it is.
4. When the consumer leaves or an error occurs, cancels the waiting read and closes the source.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.io import with_heartbeat


async def answer():
    yield "data: thinking\n\n"
    await asyncio.sleep(0.1)
    yield "data: done\n\n"


async def main():
    beats, items = 0, []
    async with aclosing(with_heartbeat(answer(), 0.02, ": still here\n\n")) as stream:
        async for piece in stream:
            if piece.startswith(":"):
                beats += 1
            else:
                items.append(piece)
    print(items, "with beats in between:", beats > 0)


asyncio.run(main())
```

Choose an interval of about half the shortest limit on the way.

## Benchmark

```bash
velopt bench io.stream_heartbeat --quick
```

A stream with pauses is received with and without beats. The items must be equal; the longest
silence and the number of beats are reported.

## Time complexity

O(items + beats). Each item costs a task.

## Space complexity

O(1): one item is read at a time, and only when the consumer asks.

## Trade-offs

- The task for each item costs more than a plain loop. For streams of many small items without
  pauses, leave it out or join the items first.
- Beats keep a connection open that nobody listens to any more only until the next write fails;
  they help to notice that, too.
- If the limits on the way are yours to set, raising them may be simpler.

## Limitations

- The receiver must ignore the beat. In a file download or a JSON body there is no such message.
- A source that blocks the event loop also blocks the beats.
- Each read runs in a task of its own. A source must not keep a cancel scope or a context variable
  open over a `yield`.
- Without `aclosing` around it, the source is closed only when the generator is collected.
- `ValueError` for an interval that is not positive, when the first item is asked for. Errors of
  the source are passed on. For one event loop and one consumer.

## Tests

`tests/io/stream_heartbeat` drives the source by hand and covers order, beats before, between and
after items, that a pending read is never cancelled by a beat, slow consumers, errors, early
stops, cancellation and closing.
