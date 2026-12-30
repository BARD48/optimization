# Latest only

`concurrency.latest_only`

## Problem

Each key press starts a search. The answers do not come back in the order of the questions, so the
answer to an old text can replace the one to the newest text, and stay. The old searches also go
on working for nobody.

## When to use it

- A new request makes the one before it worthless: search as you type, previews, a selection, a
  map section, a filter.
- The requests can be cancelled, or at least may be ignored.

## Approach

Cancel the request before, because its work is wasted, and number the requests, because a
cancellation is only a wish. Publish a result only if its number is still the newest.

## Baseline implementation

[baseline.py](baseline.py) starts every request and publishes each result when it arrives.

## Optimized implementation

[optimized.py](optimized.py):

1. `submit(work, *args)` cancels the current task, raises the number and starts the new one. It
   does not wait for the old one to end.
2. When a request ends, its number is compared with the newest. The comparison and `publish` run
   without a pause in between, so nothing can come in between them.
3. Errors of old requests are dropped like their results. Errors of the newest one go to
   `on_error`.
4. All tasks are held until they have ended. `aclose` cancels and waits for them.

## Usage

```python
import asyncio

from velopt.concurrency import LatestOnly


async def search(text):
    await asyncio.sleep(0.01)
    return text.upper()


async def main():
    async with LatestOnly(publish=print) as latest:
        for text in ("o", "op", "opt"):
            latest.submit(search, text)
            await asyncio.sleep(0)
        await latest.settled()


asyncio.run(main())
```

`submit` takes the function and its arguments, not a coroutine: a request that is replaced before
it started is never created. Use one `LatestOnly` for each thing that has a newest state.

## Benchmark

```bash
velopt bench concurrency.latest_only --quick
```

Simulated typing into many boxes, with searches of random length. `right_at_the_end` is the share
of boxes that show the answer to their last text; `work_steps` counts the steps of all searches.

## Time complexity

O(1) for each request.

## Space complexity

O(requests that have not ended): the newest, and older ones that are still cleaning up.

## Trade-offs

- If requests arrive faster than one can finish, nothing is ever published until they pause. Where
  a stale intermediate state is better than none, use `concurrency.coalesced_updates`, which lets
  the running one finish.
- Work that has already been given to a server or a thread goes on there after the cancellation.
- Do not use it for requests with effects: a cancelled one may or may not have done its part.

## Limitations

- `publish` runs on the event loop and must not block. Its errors go to `on_error`.
- An `on_error` that raises ends in the event loop's own error report.
- `submit` after `aclose` raises `RuntimeError`. Closing publishes nothing more; await `settled`
  first if the last answer is wanted.
- `aclose` waits for old requests that ignore their cancellation.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/latest_only` covers answers in every order, requests that ignore their
cancellation, errors of old and new requests, closing, and that no task is left.
