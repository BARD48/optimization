# Limit by cost

`concurrency.cost_weighted_limit`

## Problem

A rate limit counts every request the same. A page that loads many small things uses up the
allowance that was meant to protect the server from costly requests, or the limit must be set so
high that costly requests are not limited at all.

## When to use it

- Requests differ a lot in what they cost the server, and the server can tell them apart by
  route or operation.
- One class must keep a part of the allowance whatever the others do.

`layered_limits` asks several scopes (user, customer, everybody) and `fair_turns` orders waiting
work; this weighs the requests within one allowance.

## Approach

Give each cost class a price in units and let the allowance refill in units. Optionally set aside
units that only one class may spend.

## Baseline implementation

[baseline.py](baseline.py) takes one from the allowance for each request.

## Optimized implementation

[optimized.py](optimized.py): `WeightedAllowance.charge(client, cost_class)` takes the class's
reserve first and then the common part, or nothing at all, and says when to try again. An unknown
class pays the highest price.

## Usage

```python
from velopt.concurrency import WeightedAllowance

allowance = WeightedAllowance({"read": 1, "export": 10}, capacity=20, period=60)
assert all(allowance.charge("ann", "export").allowed for _ in range(2))
refused = allowance.charge("ann", "read")
assert not refused.allowed and refused.retry_after > 0
```

## Benchmark

```bash
velopt bench concurrency.cost_weighted_limit --quick
```

Traffic of cheap reads with some exports against two limits that allow the same worst-case work.
The share of reads refused and the units of work admitted are reported.

## Time complexity

O(number of reserved classes) per charge.

## Space complexity

O(`max_clients` x reserved classes).

## Trade-offs

- Prices are estimates. A class priced too low lets costly work through.
- Reserved units stay idle when their class is quiet.
- If all requests cost about the same, counting requests is simpler.

## Limitations

- The class must be set by the server, not read from the request.
- Within one process only; a forgotten client starts with a full allowance.
- Raises `ValueError` for prices that do not fit into the common part, and other bad values.
- Thread-safe, never blocks.

## Tests

`tests/concurrency/cost_weighted_limit` covers the bound on the total, reserves, unknown classes,
refusals, the wait hint, forgetting clients and concurrent callers, with a clock under control.
