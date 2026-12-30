# A short notice when silence lasts too long

`concurrency.interim_notice`

## Problem

Work with several steps takes seconds. The person waiting perceives nothing, tries again or leaves.

## When to use it

- Answers often take longer than a person waits in calm.
- The output cannot be streamed from the start: searching, calling, computing come first.
- There is a place for a notice that is not the result: a status line, a spoken filler.

## Approach

Beside the main work, ask early for one short statement about the step that is running. Deliver it
only if nothing real has arrived for a threshold, with a limit on the number and the distance. If
the statement is late or fails, use a fixed one or none. Notices are objects of their own kind, so
they cannot become part of the result.

The total time does not change. What changes is the longest silence.

## Baseline implementation

[baseline.py](baseline.py) passes the output on and says nothing before it.

## Optimized implementation

[optimized.py](optimized.py), `InterimNotices`, for one answer:

1. The work calls `step(name)`; `watch(source)` reads the output in a task of its own.
2. `ask_after` seconds into a silence, `write(step)` is started. A new step cancels it.
3. `after` seconds into the silence, the statement is delivered as a `Notice`, if it is ready and
   `accept` agrees; else one of the `fixed` texts, never the same twice in a row.
4. An item of the output cancels the writer and is delivered at once. After the first one there are
   no notices, unless `only_before_output` is off.
5. `output_begins` says that real output is on its way, so nothing more is said.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.concurrency import InterimNotices, Notice


async def statement(step: str) -> str:
    return f"I am {step}."


async def main() -> None:
    notices = InterimNotices(statement, after=0.05, ask_after=0.01)

    async def answer():
        notices.step("searching")
        await asyncio.sleep(0.1)
        yield "Found it."

    said, output = [], []
    async with aclosing(notices.watch(answer())) as stream:
        async for item in stream:
            (said if isinstance(item, Notice) else output).append(item)
    assert output == ["Found it."] and said[0].text == "I am searching."


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.interim_notice --quick
```

Slow and quick answers in virtual time. Silent and with notices are compared by the longest silence;
the output and the time until it are the same. With quick answers only there is nothing to gain.

## Time complexity

O(items + notices). Each wait for an item costs a few tasks.

## Space complexity

O(1): one item is read at a time, one statement is asked at a time.

## Trade-offs

- A written statement costs a call, also when it is never shown. A larger `ask_after` saves calls
  and leaves the writer less time.
- Notices that say little, or appear often, annoy more than silence does.
- If the output itself can start early, stream it instead.
- `io.stream_heartbeat` only keeps a connection alive; nobody sees its beats.

## Limitations

- What a written statement says is not checked for truth. `accept` can refuse a text; keep it to
  what can be decided quickly, since it runs on the event loop.
- A consumer that takes long over a notice receives the next item that much later.
- A source that blocks the event loop also blocks the notices.
- The source is read in a task for each item. It must not keep a cancel scope or a context variable
  open over a `yield`.
- One object for one answer, one event loop.

## Tests

`tests/concurrency/interim_notice` covers distances and limits, quick answers, late and failing
writers, rotation, refusal, changing steps, cancellation, and random work in which the output and
its times are the same as without notices.
