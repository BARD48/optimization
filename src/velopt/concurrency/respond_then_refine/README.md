# Respond, then refine

`concurrency.respond_then_refine`

## Problem

An answer is ready, but it waits for its extras: suggestions, related items, a better order. Each of
them is optional, and together they decide when anybody sees anything. The slowest extra is the
speed of the answer.

## When to use it

- The answer is useful without the extras.
- The consumer can take a second version: a page that is updated, a stream of events, a program that
  works on in the meantime.

This is about one answer that somebody is waiting for. Take `usable_first` when items are stored
and their enrichments have to survive a restart.

## Approach

Give the extras a short patience, answer with those that are there, and let the others go on beside
it. When they have ended, offer the answer once more, if it is any different.

## Baseline implementation

[baseline.py](baseline.py) gathers all extras and answers once.

## Optimized implementation

[optimized.py](optimized.py) is an async generator that yields one or two results:

1. All extras start at once. After `patience` seconds at most, `build` makes the answer from the
   ones that have arrived.
2. If all have ended by then, the result is `final` and nothing follows.
3. Otherwise the generator waits for the others, `limit` seconds at most, builds again and yields a
   second result only if it is different.
4. An extra that fails is left out. The consumer never sees the error; `on_error` does.
5. When the consumer is gone, the generator is closed, and the extras are cancelled with it.
6. Every result has a `revision`. `NewestShown` keeps the highest one, so a late refinement of an
   old request does not replace the answer to a newer request.

## Usage

```python
import asyncio
from contextlib import aclosing

from velopt.concurrency import NewestShown, refining


async def related():
    await asyncio.sleep(0.05)
    return ["atlas", "globe"]


def page(found):
    return {"hits": ["map"], "related": found.get("related", [])}


async def main():
    place = NewestShown()
    results = refining(page, {"related": related}, patience=0.01)
    async with aclosing(results):
        async for result in results:
            if place.offer(result):
                print("final" if result.final else "first", result.value)


asyncio.run(main())
```

Across a network, send `revision` along and compare it in the client.

## Benchmark

```bash
velopt bench concurrency.respond_then_refine --quick
```

Simulated answers with three extras, one of them slow now and then. Compare the time to the first
answer; the last answers of both variants must be equal.

## Time complexity

O(extras) plus two calls of `build`.

## Space complexity

O(extras). The first answer is kept until the second one has been compared with it.

## Trade-offs

- The consumer has to cope with a second result. A list that changes its order under somebody's
  finger is worse than one that came a little later; choose what may change.
- The work for the extras is not less. If nobody looks at the second version, close the generator
  after the first one.
- When all extras are quick, this is `asyncio.gather` with more parts.

## Limitations

- `build` runs on the event loop, up to twice, and must work without any of the extras.
- An extra that ignores its cancellation delays the end of the generator.
- Leaving the loop early without `aclosing` ends the extras only when the generator is collected.
- An error of the first `build` is raised, one of the second is reported to `on_error`, which must
  not raise itself.
- `ValueError` unless `0 <= patience <= limit`, raised when the first result is asked for.
- The default numbering of revisions is that of one process. Pass `request=` if several processes
  answer the same consumer.
- For one event loop; not thread-safe.

## Tests

`tests/concurrency/respond_then_refine` runs in simulated time and covers the moment and content
of each result, equal results, failures, limits, consumers that leave before and after the answer,
overlapping requests, and equality with the baseline on random extras.
