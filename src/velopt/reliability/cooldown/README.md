# Cooldown

`reliability.cooldown`

## Problem

A dependency is down. Every request still calls it and waits for the time-out, although the last
hundred requests have learned the answer. Threads and connections are held by waiting, so the outage
of one dependency becomes an outage of the service.

## When to use it

- Calls to a dependency that can be down for longer than a moment.
- There is something to do instead: a fallback, another replica, a clear error.

## Approach

Count failures in a row for each dependency. When there are enough, refuse calls at once for a
while. After the rest let one single call through. If it succeeds, go back to normal; if not, rest
again.

## Baseline implementation

[baseline.py](baseline.py) makes every call.

## Optimized implementation

[optimized.py](optimized.py) is a context manager around the call:

1. On entry it looks up the key. If the circuit is open and the rest is not over, it raises
   `CoolingDown` with the time that is left.
2. After the rest, the first call becomes the probe and gets a mark. Others are refused until the
   probe is over.
3. On exit, an error listed in `counts` is a failure. Any other exception shows that the dependency
   answered and counts as a success. A cancellation counts as neither, and frees the probe.
4. An open circuit is closed only by its probe. A slow call from before the outage that succeeds
   now does not close it.
5. A key without failures is not stored at all, and the number of stored keys is limited.

## Usage

```python
from velopt.reliability import Breaker, CoolingDown

breaker = Breaker(failures=2, rest=30)


def search(query):
    try:
        with breaker.guard("search-host"):
            raise ConnectionError("the host is down")  # stands for the real call
    except ConnectionError:
        return "failed"
    except CoolingDown as refusal:
        return f"not called, again in {refusal.retry_after:.0f} s"


print([search("a"), search("b"), search("c")])
```

In a coroutine, write `with breaker.guard(key): await ...`. Run the example with
`velopt demo reliability.cooldown`.

## Benchmark

```bash
velopt bench reliability.cooldown --quick
```

A worker calls three dependencies, and one of them is dead for a while. Every answer the breaker
gives must equal the answer of the baseline. The figures to look at are `waited_s`, the simulated
time spent on waiting, and `answered`.

## Time complexity

O(1) per call.

## Space complexity

O(k) for k keys with recent failures, at most `max_keys`.

## Trade-offs

- **Some calls are refused although they would have succeeded**, namely those between the recovery
  and the next probe. A shorter `rest` makes them fewer and the waiting longer.
- For a dependency without a replacement whose errors are quick (a refused connection), the breaker
  saves little.
- Rare failures among many successes never open the circuit, because only failures in a row count.
  To react to a share of failures, use a window of outcomes instead.

## Limitations

- State is kept per process. Each process learns about an outage by itself.
- A probe that never ends keeps all others out. Every call needs a time limit of its own.
- `CoolingDown` has a `retry_after` attribute. `ValueError` is raised for limits that make no sense.
- Safe for threads and for tasks. The lock is held only for bookkeeping, never during the call.
- Choose `counts` with care: if errors of the caller are listed, bad requests of one client stop the
  calls of all.

## Tests

`tests/reliability/cooldown` uses an injected clock. It covers opening, resting, one probe among
many threads, a failing and a cancelled probe, late answers, errors that prove an answer, separate
and forgotten keys, and coroutines.
