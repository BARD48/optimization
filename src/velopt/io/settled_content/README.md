# Take the page when its content has settled

`io.settled_content`

## Problem

A page or a view that is filled by scripts gives no reliable signal that it is finished. A fixed
pause is too long for most pages and too short for the slow ones. Waiting until the network is quiet
does not help much: some pages poll for ever, and others are quiet long before they are drawn.

## When to use it

- A program reads rendered pages or views: a crawler, a test, a report made from a dashboard.
- There is no element, event or status that says "done" for all the pages in question.
- The visible main text is what is wanted, and reading it costs little compared with waiting.

## Approach

Watch the text itself. Read it at short intervals. It is finished when it has a minimum length, shows
no sign of being busy, and its signature (length and digest) has been the same for several readings
in a row. A hard limit ends the wait; what is there is returned and marked as not settled.

## Baseline implementation

[baseline.py](baseline.py) waits a fixed time and reads once.

## Optimized implementation

[optimized.py](optimized.py), `wait_for_settled(read, ...)`:

1. `read` is any async callable that returns the visible text. No browser is assumed.
2. `busy(text)` tells whether the page still shows that it is working: a placeholder, a spinner, a
   progress bar. A busy or too short reading starts the count again.
3. `normalise` removes what changes for ever, such as a clock or a counter, from the signature. The
   returned text is as read.
4. The limit includes the time of the readings themselves. A reading that hangs is cancelled.
5. One failed reading does not end the wait; `max_errors` failures in a row raise the last one.

## Usage

```python
import asyncio
from velopt.io import wait_for_settled


async def main():
    shown = iter(["Loading", "Half", "Half and whole", "Half and whole", "Half and whole"])

    async def read():
        return next(shown)

    result = await wait_for_settled(read, busy=lambda text: text == "Loading", interval=0.01)
    print(result.settled, result.text, result.readings)


asyncio.run(main())
```

Run the example with `velopt demo io.settled_content`.

## Benchmark

```bash
velopt bench io.settled_content --quick
```

Simulated pages, most of them finished early and some late, read in virtual time. The fixed pause is
long enough for the slowest, so that both ways return the same texts. `waited_s` is the simulated
time, `readings` the price paid for it. In `all_late` every page needs nearly the whole pause: then
watching saves nothing and only reads more often.

## Time complexity

O(readings × length of the text): each reading is normalised and digested.

## Space complexity

The latest text and two signatures.

## Trade-offs

- Every finished page costs `(same - 1) * interval` seconds of confirmation, and the reading that
  starts it.
- More readings in a row, or longer intervals, are safer and slower.
- Reading a large document again and again has a price of its own. Read the main region only.
- If the page offers a signal of its own that can be trusted, wait for that instead.
- A variant of the same question is `concurrency.plateau_stop`, which stops a repair loop on a
  count, and `measurement.idle_between_arms`, which waits for queues to be empty several times.

## Limitations

- **A pause in the middle that lasts longer than the readings span is taken for the end.** What is
  shorter than `(same - 1) * interval` is never taken; nothing else is promised. Give a `busy` check
  where the page has one.
- A text that changes for ever and is not normalised never settles; the limit ends the wait.
- A normaliser that removes too much makes an unfinished page look still.
- A reader that fails often, but not `max_errors` times in a row, may never give `same` readings in a
  row.
- A reader or `busy` check that blocks the event loop instead of awaiting cannot be cut off by the
  limit.
- Text that is finished but wrong, such as an error message, settles like any other. Check what came.
- One event loop. No state is kept between calls.

## Tests

`tests/io/settled_content` reads simulated pages with timetables in virtual time: placeholder, parts,
a short and a long pause in the middle, a ticking clock with and without a normaliser, single and
repeated errors, a slow and a hanging reader, and cancellation. A randomised test checks that no
state shorter than the promised span is ever taken.
