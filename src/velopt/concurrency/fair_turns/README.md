# Fair turns

`concurrency.fair_turns`

## Problem

Several customers, users or projects share one queue. One of them sends a thousand jobs at once.
In a first-in, first-out queue everybody who comes later waits for all of them, also those who only
want one small thing. A limit for each tenant would help, but it leaves the workers idle when
nobody else is there.

## When to use it

- Jobs of several tenants share the same workers.
- Some tenants send in bursts, or far more than others.
- The queue is in your process, and you decide what runs next.

## Approach

Let tenants take turns. Each turn serves one job, then the next tenant is up. Within a tenant its
flows (users, sessions, imports) take turns in the same way, and each flow is served in order. If
only one tenant has jobs, it gets every turn, so nothing is wasted.

## Baseline implementation

[baseline.py](baseline.py) is a `deque` with the same methods. It ignores tenant and flow.

## Optimized implementation

[optimized.py](optimized.py) keeps two levels of `OrderedDict` over a `deque`: tenant, flow, items.
The first entry of each level is next. After a turn the entry moves to the end, or disappears when
it has nothing left. A tenant that comes back starts at the end, so leaving and returning brings no
advantage.

`OrderedDict` and not `dict`, because its first entry is found in O(1) even when entries are
removed from the front all the time.

## Usage

```python
from velopt.concurrency import FairQueue

queue = FairQueue()
for number in range(1000):
    queue.push(f"import {number}", tenant="north", flow="nightly import")
queue.push("one question", tenant="south")

print(queue.pop())  # import 0
print(queue.pop())  # one question
print(len(queue), "jobs of", queue.tenants, "tenant are left")
```

Run the example with `velopt demo concurrency.fair_turns`.

## Benchmark

```bash
velopt bench concurrency.fair_turns --quick
```

A busy tenant fills the queue, others add a few items. Both queues must serve the same items, and
each flow in the same order. `worst_quiet` is the latest place at which a quiet tenant was served
first; the time shows what the turns cost.

## Time complexity

O(1) for `push` and `pop`. The baseline is O(1) as well, with fewer steps.

## Space complexity

O(items + tenants and flows that have items waiting). Nothing is kept of the others.

## Trade-offs

- More steps for each item than a `deque`. That matters only if the jobs are tiny.
- A busy tenant's jobs finish later than in a plain queue. That is the purpose.
- Turns count jobs, not time. If one tenant's jobs are much longer than another's, it still gets
  more of the workers. Split long jobs, or limit how many jobs of a tenant run at once.

## Limitations

- Not thread-safe. Use it from one event loop, or hold a lock around `push` and `pop`.
- It does not wait: `pop` on an empty queue raises `IndexError`. Combine it with a condition or a
  semaphore that counts the items.
- Inside one flow the order is that of arrival. Smallest first is a possible order there, with a
  limit on how long a large item can be overtaken; `FairQueue` does not offer it.
- A target that is closed for a while after a refusal is not known to the queue. The caller should
  skip the calls for it, so that the others are not blocked behind them, and a refused call should
  keep its place. `push` puts an item at the end, so keep refused calls in your own structure.
- No limit on the length, and no weights: all tenants are equal.
- A tenant that can invent new tenant names gets a turn for each. Take the name from the login, not
  from the request.

## Tests

`tests/concurrency/fair_turns` compares the order with a simple model under random load, and checks
that no tenant waits longer than one turn of each other tenant, that more flows bring no more turns,
that tenants vanish when they are done, and the edges: one tenant, `None`, an empty queue.
