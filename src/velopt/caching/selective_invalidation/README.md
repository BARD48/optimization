# Forget only decisions a rule change can turn

`caching.selective_invalidation`

## Problem

Access decisions are cached, because each one is checked against many rules. To be safe, the cache
belongs to a hash of all rules, so when an administrator changes one rule for one person, the
decisions about everybody are made again, all at once.

## When to use it

- Many decisions are cached, and evaluating one is expensive.
- Rules are changed one at a time, in normal operation.
- The effect of a rule is simple: it permits or it forbids, and "forbid" wins.

## Approach

Ask what a change can do. A new "deny" can only turn allowed requests, a new "allow" only denied
ones; for a removed rule it is the other way round. And a rule can only turn requests it applies
to. Everything else stays.

## Baseline implementation

[baseline.py](baseline.py) compares a hash of all rules and clears the decisions if it differs.

## Optimized implementation

[optimized.py](optimized.py):

1. `replace` takes the complete new list of rules and compares it with the old one by the rules'
   ids. A changed rule counts as one that went and one that came.
2. For each cached decision only the conditions that could turn it are checked: for "allowed" the
   new denies and the removed allows, for "denied" the new allows and the removed denies. If one
   of them matches, the decision is forgotten and made again when it is asked for.
3. If a changed rule has another effect than "allow" or "deny", all decisions are forgotten.
4. A decision that was being made while the rules were replaced is returned to its caller, but not
   kept.

## Usage

```python
from velopt.caching import RuleCache
from velopt.caching.selective_invalidation import Rule


def matches(condition, request):
    group, folder = condition
    return group in request.groups and request.path.startswith(folder)


class Request:
    def __init__(self, groups, path):
        self.groups, self.path = frozenset(groups), path

    def __hash__(self):
        return hash((self.groups, self.path))

    def __eq__(self, other):
        return (self.groups, self.path) == (other.groups, other.path)


rules = [Rule(1, "allow", ("staff", "/")), Rule(2, "deny", ("guests", "/finance/"))]
access = RuleCache(rules, matches)
assert access.decide(Request({"staff"}, "/finance/2024"))
assert not access.decide(Request({"staff", "guests"}, "/finance/2024"))

forgotten = access.replace([*rules, Rule(3, "deny", ("staff", "/finance/2024"))])
assert forgotten == 1
assert not access.decide(Request({"staff"}, "/finance/2024"))
```

The request must contain everything a condition looks at, here the groups. If the groups of a user
change, that is another request.

## Benchmark

```bash
velopt bench caching.selective_invalidation --quick
```

Rules are edited one at a time, and after each edit all requests are decided. All decisions must
be equal; time and the number of evaluations (`evaluated`) are compared.

## Time complexity

`replace` is O(rules + decisions × changed rules). Evaluating everything again would be
O(decisions × rules). `decide` is O(1) for a remembered decision.

## Space complexity

At most `max_decisions` requests with their answers.

## Trade-offs

- If all rules change at once, for example after an import, comparing costs more than it saves:
  each decision is checked against every changed rule before it is forgotten.
- `replace` holds the lock while it looks through the decisions. With very many of them, callers
  wait for that moment.
- For few decisions or few rules, clearing everything is simpler and fast enough.

## Limitations

- An `evaluate` of your own must keep the promises in its description. "The first matching rule
  wins" does **not**: there the order matters.
- Conditions must be compared by `==`, so make them of tuples and texts, not of functions.
- A time or a setting that `matches` looks up somewhere else is not noticed when it changes.
- `ValueError` for two rules with one id, for an unknown effect in `deny_overrides`, and for
  `max_decisions` below 1.
- If `matches` raises during `replace`, the new rules are in use, all decisions are forgotten, and
  the exception reaches the caller.
- Thread-safe.

## Tests

`tests/caching/selective_invalidation` compares all decisions with a full evaluation after
thousands of random changes, checks that decisions out of reach are really kept, and covers
unknown effects, failures, and changes during an evaluation.
