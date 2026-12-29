# Ask whether the input is complete

`concurrency.judged_end_of_input`

## Problem

Input comes in bursts without an end marker: typed or spoken commands, a feed of lines, sensor
events. A short silence limit cuts it off in the middle. A long one adds that delay to every answer.

## When to use it

- Pauses inside an input and pauses after it overlap, so no single limit fits.
- What has arrived often shows whether it is complete.
- There is a judge that is much quicker than the long limit: a rule, a small model.

## Approach

After a short pause, ask the judge. "Complete" closes the input, but not before a minimum pause.
"Incomplete" leaves it open, and after a longer pause the judge is asked once more. A long silence
limit and a hard maximum close it in any case.

## Baseline implementation

[baseline.py](baseline.py): the input is complete after a fixed silence.

## Optimized implementation

[optimized.py](optimized.py), `EndOfInput`, a state machine without a clock of its own:

1. `add` takes a piece and begins a new pause with its own number.
2. `poll` says what to do now: nothing, ask (`Question`) or close (`CompleteInput`).
3. `answer` takes the verdict. One on an earlier pause is ignored.
4. A question without an answer within `judge_limit` has failed. After several failures in a row the
   judge is left alone for a while.
5. `next_due` is the time of the next `poll`; `flush` hands out the rest when the source ends.

## Usage

```python
from velopt.concurrency import EndOfInput, Question

end = EndOfInput(quiet=0.3, minimum=0.5, long_quiet=3.0)
end.add("turn on the light", now=10.0)
question = end.poll(end.next_due())
assert isinstance(question, Question)
end.answer(question, True, now=10.4)
assert end.poll(10.5).reason == "judged"
```

[example.py](example.py) shows the loop around it: it waits for the next piece, the next verdict
or `next_due`, whichever comes first, and runs the judge in a task.

## Benchmark

```bash
velopt bench concurrency.judged_end_of_input --quick
```

A stream of inputs in simulated time, where the speaker sometimes stops to think. A short limit, a
long limit, the judged close and a judge that never answers are compared by the wait after the last
fragment and by the inputs cut in the middle. Every variant must hand out every fragment once.

## Time complexity

O(1) for each call, except that a question and a close copy the pieces held.

## Space complexity

O(pieces of the open input). The hard maximum bounds how long it can grow, not how fast.

## Trade-offs

- The judge is asked up to twice for each pause. With a paid or busy judge count that.
- A judge that says "complete" too early cuts the input, as a short limit does. A second question
  cannot take that back.
- A "no" that is wrong costs the whole long limit.
- If pauses inside an input are always short, a short limit is better and simpler.

## Limitations

- Input below `min_size` stays until more comes or `flush` is called. Also the hard maximum does not
  close it.
- The hard maximum and the long limit act only when `poll` is called: keep the timer of `next_due`.
- A closed input is closed. A piece that arrives afterwards starts a new one.
- The judge is run by the caller, who also has to cancel it when its question is void.
- Times must not go backwards. One machine for one stream; not thread-safe.

## Tests

`tests/concurrency/judged_end_of_input` compares random timelines with a plain simulation of the
rules and covers reopening, void and late verdicts, small fragments, the maximum and the switching
off of a failing judge.
