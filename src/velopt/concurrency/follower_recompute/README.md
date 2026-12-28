# Followers take over

`concurrency.follower_recompute`

## Problem

When many callers ask for the same thing at the same time, one computes and the others wait for
its result. The common way to write that ties them together: if the first caller is cancelled,
because its client hung up or its timeout ran out, the shared computation is cancelled, and all
the others are thrown out as well.

## When to use it

- Equal requests arrive together: a popular page, an expired cache entry, a token to renew.
- Callers can be cancelled independently of each other.
- Repeating the computation is allowed.

## Approach

Followers wait for the leader's outcome, not on its task. An outcome can be a value, an error, or
"the leader is gone". In the last case one follower becomes the leader.

## Baseline implementation

[baseline.py](baseline.py) starts one task, and all callers await it.

## Optimized implementation

[optimized.py](optimized.py):

1. The first caller puts a future into a table and computes in its own task.
2. Followers wait for the future with `asyncio.wait`, so their own cancellation does not touch it.
3. A value or an error of the leader is passed to all followers.
4. If the leader is cancelled, its future is cancelled after its cleanup has ended. The first
   follower to wake finds the table empty and takes the leader's part; the others find it there
   and wait again.

## Usage

```python
import asyncio

from velopt.concurrency import guarded_shared


@guarded_shared
async def load_page(number):
    print("loading", number)
    await asyncio.sleep(0.01)
    return f"page {number}"


async def main():
    print(await asyncio.gather(load_page(1), load_page(1), load_page(2)))


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.follower_recompute --quick
```

Groups of equal requests; in some groups the first one is cancelled half way. `let_down` counts
the callers that nobody cancelled and that got nothing; `computations` counts the work.

## Time complexity

O(1) for each caller, plus one computation for each group. Each cancelled leader adds a new start.

## Space complexity

O(different arguments that are being computed).

## Trade-offs

- The work of a cancelled leader is lost, and the followers wait for a whole new computation. If
  it takes long, run it in a task that belongs to nobody in particular (see
  `concurrency.owned_tasks`) and let it finish.
- It is no cache. A call that comes after the end computes again.
- Where nobody is ever cancelled, the plain way does the same.

## Limitations

- Positional, hashable arguments only.
- All followers get the same object. If it can be changed, they must agree not to.
- An error is shared too, as the same exception object. The next call after it tries again.
- If the function itself raises `CancelledError`, each follower tries in turn, one at a time.
- For one event loop at a time. It is not thread-safe.

## Tests

`tests/concurrency/follower_recompute` cancels leaders and followers at different moments, singly
and in a row, and checks that one computation runs at a time, that nobody is let down, and that
the table is empty in the end.
