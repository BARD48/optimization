# Reserve for the final step

`concurrency.reserve_final_step`

## Problem

A run may make so many calls and take so many seconds: a search in several rounds, a crawl, an
agent with tools. When the budget is used up, the run fails, and everything it has found is lost,
because nothing is left to put it into an answer.

## When to use it

- The work goes on in steps, and what is there after some of them is already useful.
- A last step turns the findings into the result, and it needs a call or some time itself.
- The caller prefers a partial answer that says so to an error.

## Approach

Give the steps a smaller budget than there is. When that is used up, stop them, and let the closing
step work with what they left, using the part that was kept back. Mark the result as partial.

## Baseline implementation

[baseline.py](baseline.py) gives the whole budget to the work. The closing step gets what is left,
and if that is nothing, the run fails.

## Optimized implementation

[optimized.py](optimized.py):

1. Keeps back `reserve_calls` and `reserve_seconds`, at most `max_share` of each.
2. Runs `work(allowance)` with the rest. `allowance.spend()` raises `BudgetSpent` when only the
   reserve is left, and when the time is over the work is cancelled.
3. Runs `close(allowance, cut_by)` exactly once, with everything that is left.
4. Returns `Closed(value, cut_by)`, whose `partial` says whether the work was cut off.

Nested steps get `allowance.part(calls=..., seconds=...)`. A part can only be smaller than what it
is taken from, and what it spends is taken from both, so no step ever sees the reserve.

## Usage

```python
import asyncio

from velopt.concurrency import BudgetWithReserve


async def main():
    notes = []

    async def work(allowance):
        for question in ("size", "weight", "price"):
            allowance.spend()  # before each call
            await asyncio.sleep(0.01)
            notes.append(question)

    async def close(allowance, cut_by):
        return "report on " + ", ".join(notes)

    closed = await BudgetWithReserve(calls=3, seconds=30).run(work, close)
    print(closed.value, closed.partial, closed.cut_by)


asyncio.run(main())
```

| Name | Meaning |
|---|---|
| `calls`, `seconds` | the whole budget of a run |
| `reserve_calls`, `reserve_seconds` | what the closing step needs; default 1 and 5 |
| `max_share` | the reserve is never a larger share than this; default one half |
| `allowance.calls_left`, `allowance.seconds_left` | for time limits of single calls |

## Benchmark

```bash
velopt bench concurrency.reserve_final_step --quick
```

Runs of different length ask questions one after another and write a summary, in simulated time.
The notes in a partial summary must be the first ones of the full run. `lost_runs` counts runs
that failed, `notes_delivered` the notes that reached a summary.

## Time complexity

O(1) for each `spend`, or O(d) in a part that is nested d deep.

## Space complexity

O(1).

## Trade-offs

- A run that would have fitted exactly can now be cut a little early, because the reserve was not
  needed in full. Choose it as small as the closing step allows.
- If a partial result is worth nothing, the reserve is only a smaller budget.
- The findings must be kept outside of `work`, where `close` can read them.

## Limitations

- If parallel branches share a budget of units that are only known after a call, reserve the worst
  case (the input plus the largest allowed output) before each call, lower the call's own ceiling to
  what is left, and give nothing back for a failed attempt that may have been charged. Cap the total
  time slept between retries too. This module counts calls and seconds only and does none of that
  for you.
- `BudgetSpent` leaves `run` only if the closing step needs more than there is.
- Another error of `work`, and a cancellation of the caller, are passed on, and `close` does not
  run. Its own errors are passed on too, and it is not repeated.
- `partial` is also set if the work itself caught a refusal of its allowance and went on.
- The time limit cancels the work at its next `await`. A cleanup that takes long uses the reserve,
  and code that blocks the event loop is not stopped.
- One event loop. `clock` must run like the loop's own time; the default does.
- `ValueError` for a budget that is not above 0, a negative reserve or `max_share` outside 0 to 1.

## Tests

`tests/concurrency/reserve_final_step` covers random runs against both limits, small budgets,
nested parts, groups of tasks, time limits inside of the work, errors, cancellation, and that the
closing step runs once.
