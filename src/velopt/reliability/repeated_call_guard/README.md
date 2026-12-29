# Repeated call guard

`reliability.repeated_call_guard`

## Problem

A program chooses its next call from the answers it has so far: an agent, a crawler, a planner. Now
and then it gets stuck. It asks what it has already asked, with the arguments in another order, or
tries again and again what fails. A limit of steps ends this only after all steps have been paid
for, and the run has nothing to show.

## When to use it

- What comes next is decided by something that may repeat itself.
- Calls cost time, money or room in a history of limited length.

## Approach

Recognise equal calls and count how many calls in a row brought nothing new. The first repetition
costs no call, because the answer is known. Then tell the loop that it goes in circles. If that does
not help, take the option away.

## Baseline implementation

[baseline.py](baseline.py) lets every call through; the loop around it has a limit of steps.

## Optimized implementation

[optimized.py](optimized.py):

1. `before(name, arguments)` comes first. It returns an `Advice`: run the call, take the known
   `answer`, or accept that the option is `withdrawn`.
2. `after(name, arguments, answer, failed=...)` reports a call that was made.
3. A call is known by a digest of its name and arguments. The order of the arguments does not
   matter; every other difference does. `1`, `2` and `"1"` are three different calls.
4. Calls that differ only in letter case or white space are made, because the answer may be another
   one. If it is the same, the call counts as a repetition.
5. Each option has a count of repetitions and failures in a row. At `warn_after` a `warning` for the
   loop is added, at `withdraw_after` the option is withdrawn for the rest of the run. Something new
   sets the count back.
6. Names in `changing` always run: polling, and calls with an effect. After an effect, `forget()`
   drops the known answers, which may be out of date.

It makes no calls itself, so it serves ordinary and `async` loops.

## Usage

```python
from velopt.reliability import RepeatGuard


def search(text, page):
    return f"page {page} of {text!r}"


guard = RepeatGuard(changing=["job_status", "save"], warn_after=2, withdraw_after=4)

for page in (1, 2, 2, 2, 2, 2):  # a loop that gets stuck
    arguments = {"text": "opening hours", "page": page}
    advice = guard.before("search", arguments)
    if advice.withdrawn:
        print(advice.warning)
        break
    if advice.run:
        answer = search(**arguments)
        warning = guard.after("search", arguments, answer)
    else:
        answer, warning = advice.answer, advice.warning
    print(answer, "|", warning)

print("do not offer:", set(guard.withdrawn))
```

## Benchmark

```bash
velopt bench reliability.repeated_call_guard --quick
```

Simulated runs that need some facts; a part of them gets stuck. Compare the calls that were made and
the runs that ended at the limit of steps. Calls take no time here, so the time is the price of the
guard alone.

## Time complexity

Two digests for a call that is made and one for a repetition, each linear in the size of the
arguments. Answers of similar calls are compared once.

## Space complexity

The last `remember` answers, and a number for each of the last `remember` options.

## Trade-offs

- A withdrawn option is gone for useful calls too. Set `withdraw_after` high for an option without
  which the run cannot succeed.
- An answer from memory may be old. Declare as `changing` whatever may be different a moment later.
- If the order of the calls is fixed in the program, there is nothing to guard; for equal calls of
  many users take a cache.

## Limitations

- Loops that change something each time, for example a number, are not noticed. Keep a limit of
  steps or of cost as well.
- Equal calls that are started at the same time all run. `caching.single_flight` joins
  them.
- A forgotten `changing` for a call with an effect means that its second time does nothing.
- The number of answers is limited, not their size. They are not copied: do not change them.
- `TypeError` for arguments that are not made of plain values, `ValueError` for limits that make no
  sense.
- Thread-safe. For one run: a guard shared by several runs mixes them up.
- Free text that is worded anew each time counts as a new call. Such an argument can be reduced to
  its set of content words, keeping the numbers, before it is passed to the guard; the call itself
  still gets the original text.

## Tests

`tests/reliability/repeated_call_guard` covers the three stages, calls that differ in one value,
similar calls, failures, polling, writes in between, bounded memory, threads, and random loops that
must never get the answer of another call.
