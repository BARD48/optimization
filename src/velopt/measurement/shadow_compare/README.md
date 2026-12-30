# Shadow comparison

`measurement.shadow_compare`

## Problem

The new function passed its tests and is faster. Real input is stranger than tests, though: a rare
case is handled differently, and after the switch somebody gets a wrong answer before anybody
notices. Yet without real input the case is never found.

## When to use it

- Replacing a parser, a ranking, a calculation or a query by a faster one.
- Moving to another library or service that should give the same answers.
- When a mistake would be expensive and the function changes nothing outside itself.

## Approach

Keep the old function in charge. For a sample of real calls run the new one as well, compare the
results and report differences. Its results and errors are never returned.

## Baseline implementation

[baseline.py](baseline.py) switches: from then on everybody gets the results of the new function.

## Optimized implementation

[optimized.py](optimized.py):

1. Calls the old function and returns its value or raises its exception, always.
2. For a random share `sample` of the calls it copies the arguments before and the result after, and
   hands them to one thread.
3. That thread runs the new function and compares. Two exceptions are equal if they have the same
   type. A difference is counted and given to `on_difference`.
4. At most `max_pending` comparisons wait or run. Above that they are dropped and counted, so a slow
   or hanging new function costs the callers nothing more.
5. Errors of the comparison itself are counted, not raised.
6. After the date `until` nothing is sampled any more. A forgotten experiment ends by itself.

## Usage

```python
from datetime import UTC, datetime, timedelta

from velopt.measurement import ShadowRunner


def words(text: str) -> int:
    return len(text.split())


def words_faster(text: str) -> int:
    return text.count(" ") + 1


end = datetime.now(UTC) + timedelta(days=14)
with ShadowRunner(words, words_faster, until=end, sample=1, on_difference=print) as count:
    print([count(text) for text in ("one two", "one  two", "")])
print(count.counts)
```

## Benchmark

```bash
velopt bench measurement.shadow_compare --quick
```

Both variants must agree on ordinary bills. `wrong_returned` counts wrong totals that reached the
caller, `mistakes_found` the differences that were reported.

## Time complexity

The old function, plus a copy of arguments and result for a sampled call. The new function and the
comparison run in the other thread and share the processor with everything else.

## Space complexity

O(`max_pending`) copies of arguments and results, and one thread.

## Trade-offs

- The work of the new function comes on top for sampled calls. Start with a small share.
- A small sample finds rare mistakes late. Run it until enough calls were compared, and look at
  `dropped`: what is dropped under load may be just the interesting part.
- The old function is not made faster. This is the step before the switch, not the switch.

## Limitations

- The new function must have no effects: no writes, no mails, no charged calls. It really runs.
- It runs in another thread, a little later. It sees no context variables or thread locals of the
  caller, and data that changed meanwhile gives a false difference.
- Coroutine functions raise `TypeError`. Generators cannot be copied and are counted as `errors`.
- `snapshot` is `copy.deepcopy` and is paid by the caller. For values that nobody changes, pass
  `lambda value: value`.
- Results without a plain `==`, such as arrays or rounded numbers, need their own `equal`.
- A thread cannot be stopped. If the new function hangs, `close()` returns `False` after `wait`
  seconds, and the thread stays until the program ends.
- Create it in the process that uses it, and close it.
- A shadow run that uses a limited resource of the real traffic, such as connections or a quota,
  delays real calls although nobody waits for it. Give it its own small share, or low priority.

## Tests

`tests/measurement/shadow_compare` checks that value and exception of the old function reach the
caller unchanged when the new one is wrong, fails, hangs or changes its arguments; also sampling,
the end date, dropping when busy, contained errors, closing and exact counts with several threads.
