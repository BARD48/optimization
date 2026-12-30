# Start on the predicted input

`concurrency.predicted_input_start`

## Problem

Costly work waits until it is certain that its input is complete: the end of a message, of an
upload, of a sequence of edits. Most of the time the input was already final at the first sign of
completion, and the wait in between is lost.

## When to use it

- There is an early, mostly right sign that the input is complete, and a later, certain one.
- The work only reads and computes.
- Some wasted runs are cheaper than the waiting.

Take `early_start` when the input is already certain, `race_cheap_path` to race two ways to the same
answer and `prefetch_one` for the next item of a sequence. Here the input itself is a guess.

## Approach

Start on the probable input. When the final input arrives, compare digests: the same means the
running work is used, different means it is cancelled and the work starts again.

## Baseline implementation

[baseline.py](baseline.py) starts the work when the input is confirmed.

## Optimized implementation

[optimized.py](optimized.py): `PredictedStart.propose` starts one speculative run;
`confirm(final)` returns its result if the digest matches and otherwise runs the work on the final
input. When the share of bad guesses grows above `max_discard_share`, no new runs are started, but
the guesses are still compared, so speculation resumes by itself.

## Usage

```python
import asyncio

from velopt.concurrency import PredictedStart


async def count_words(text: str) -> int:
    await asyncio.sleep(0.01)
    return len(text.split())


async def main() -> None:
    starter = PredictedStart(count_words)
    starter.propose("a b c")
    result = await starter.confirm("a b c")
    assert (result.value, result.speculated) == (3, True)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.predicted_input_start --quick
```

A series of requests in virtual time, where the final text sometimes differs from the probable one.
The wait after confirmation and the number of runs are reported.

## Time complexity

One digest per proposal and confirmation, O(size of the input).

## Space complexity

The input and result of at most one speculative run.

## Trade-offs

- Every wrong guess is paid for in full or in part. With a costly or metered service count that.
- It saves at most the time between the two signs.
- A digest of a very large input is not free.

## Limitations

- The work must have no visible or persistent effect; store or send after `confirm` returns.
- Cancelled work that ignores cancellation runs on; `discard` waits for it.
- A speculative run that raised is repeated on the final input; the second error is raised.
- One instance per stream of inputs, one event loop; not thread-safe.

## Tests

`tests/concurrency/predicted_input_start` covers matching and differing input, replacement,
pausing and resuming, failures, cancellation and that no task is left behind.
