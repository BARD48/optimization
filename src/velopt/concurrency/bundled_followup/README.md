# Bundled follow-up checks

`concurrency.bundled_followup`

## Problem

A caller that works step by step, such as an editor, a script or a model that uses tools, asks
after every step for the same cheap check of what it just changed. Each check is one more round
trip, and the answer is read and paid for separately.

## When to use it

- The follow-up is predictable, cheap and only reads.
- The round trip costs clearly more than the check.
- The step knows which outputs it changed.

`carry_facts` hands what a writer already knows to the next step; this runs the next question
along with the step.

## Approach

Run the step, then the checks on the changed outputs, and answer once with the result and the
findings.

## Baseline implementation

[baseline.py](baseline.py) sends the step, then each check, as separate trips.

## Optimized implementation

[optimized.py](optimized.py): `with_checks` awaits the step, runs the checks together on
`changed(result)` under one time limit and returns `Checked(result, findings, unchecked)`.

## Usage

```python
import asyncio

from velopt.concurrency import with_checks


async def save() -> str:
    return "a\tb"


async def tabs(texts):
    return [f"tab in {text!r}" for text in texts if "\t" in text]


async def main() -> None:
    answer = await with_checks(save, {"tabs": tabs}, changed=lambda text: [text])
    assert answer.findings["tabs"] == ["tab in 'a\\tb'"]


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.bundled_followup --quick
```

A series of edits, each followed by two checks, with a simulated round trip. Round trips and
virtual seconds are reported; the findings must be the same.

## Time complexity

The step, plus the slowest check (at most the time limit), plus one round trip.

## Space complexity

The list of changed items and the findings.

## Trade-offs

- A check the caller would not have asked for is wasted work, and its findings are more to read.
- The answer waits for the checks, up to the limit.
- With a local, free round trip there is nothing to save.

## Limitations

- Checks must have no side effects; this cannot be enforced.
- A check that ignores cancellation delays the answer beyond the limit.
- Errors of a check are reported in `unchecked`, errors of the step are raised.
- Cancellation cancels the checks. One event loop.

## Tests

`tests/concurrency/bundled_followup` covers equality with separate trips, unchanged outputs,
failing and slow checks, a failing step, cancellation and left-over tasks.
