# Retry policy

`reliability.retry_policy`

## Problem

A call fails and is repeated in a loop with a fixed pause. The library below repeats as well, and so
does the service above, so one request becomes dozens. All clients that failed together come back
together, and a server that was about to recover is knocked down again. Errors that can never pass
are repeated too.

## When to use it

- Calls over a network to something that is sometimes briefly unavailable.
- Several layers of the same program call each other and each one might retry.

## Approach

Let exactly one layer repeat. Repeat only errors that can pass, and only calls that may safely
happen twice. Spread the waits at random. Limit the attempts, the total time, the repeated
time-outs, and the share of retries among all calls.

## Baseline implementation

[baseline.py](baseline.py) repeats every error after the same pause.

## Optimized implementation

[optimized.py](optimized.py) asks these questions after each error and gives up at the first "yes".
The reason is attached to the error as a note.

1. Is the error permanent, that is, not in `transient` or `timeouts`?
2. Is another policy already repeating the call that contains this one? A context variable tells.
3. Did the caller not declare the call idempotent?
4. Are the attempts used up? Did more attempts time out than `timeout_retries` allows?
5. Would the next attempt begin after `total` seconds?
6. Is the shared `RetryBudget` empty?

Otherwise it waits a random time between zero and a ceiling that doubles with each failure (full
jitter). If the server said how long to wait, the random part comes on top, so clients with the same
hint do not return in the same moment.

## Usage

```python
from velopt.reliability import Retry, RetryBudget, Transient

policy = Retry(attempts=4, total=20, base=0.01, budget=RetryBudget(share=0.1))
answers = iter([ConnectionError("reset"), Transient("busy", retry_after=0.01), "fine"])


def request():
    answer = next(answers)
    if isinstance(answer, Exception):
        raise answer
    return answer


print(policy.call(request, idempotent=True))
```

For coroutines use `await policy.acall(request, idempotent=True)`. Translate errors of your client
library into `Transient` where a repetition makes sense, or name their classes in `transient=`. Run
the example with `velopt demo reliability.retry_policy`.

## Benchmark

```bash
velopt bench reliability.retry_policy --quick
```

Many clients start during a short outage, and some of them send an invalid request. Both variants
must end with the same answers. The figures to look at are `calls`, the load on the server, and
`worst_tenth_of_a_second`, the largest wave of returning clients. The clock is simulated.

## Time complexity

O(1) per attempt.

## Space complexity

O(1) per call.

## Trade-offs

- A random wait can be longer than a fixed one, so a single client may see the recovery a little
  later. What is won is the load on the server.
- If only one client exists and the outage is short, a fixed pause does as well.
- For an outage that lasts, retries are the wrong tool. Combine them with `reliability.cooldown`,
  which stops calling for a while.

## Limitations

- `call` and `acall` need `idempotent` every time. If a call that is not idempotent fails, even a
  refused connection is not repeated; decide such cases yourself.
- Nested policies are recognised through a context variable: in the same thread or task, in tasks
  started inside, and in `asyncio.to_thread`. A plain thread pool does not carry it along.
- `total` limits when an attempt may begin, not how long it takes. Give the call a time limit.
- A policy has no state and is safe to share; `RetryBudget` is protected by a lock. `acall` passes a
  cancellation on at once. For `call`, use the `wait` method of a `threading.Event` as `sleep`; a
  policy with such a `sleep` ends its waiting when the event is set.
- The last error is raised as it is. Wrong arguments raise `ValueError`.

## Tests

`tests/reliability/retry_policy` uses an injected clock and random source. It covers the limits one
by one, hints, permanent errors, calls that are not idempotent, nested policies in threads and
tasks, the shared budget, and cancellation during the call and during the wait.
