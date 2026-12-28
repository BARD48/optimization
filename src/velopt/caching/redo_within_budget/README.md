# Redo within a budget

`caching.redo_within_budget`

## Problem

Decisions are stored: classifications, access results, screening verdicts. New rules make all of
them stale at once. Deciding them all again at once overloads the service that decides; dropping
them leaves no answer until each has been remade.

## When to use it

- Deciding is costly or rate limited, and there are many stored decisions.
- An old decision is, for a while, better than none, at least for most of them.

`stale_while_refresh` refreshes one value after it expires, `selective_invalidation` finds which
decisions a rule change can affect and `changed_step_replay` recomputes changed pipeline steps;
this spreads the unavoidable redoing over time.

## Approach

Keep each decision with its rules version. Serve old ones marked, redo them within a budget per
period, the asked ones first, and withhold those that must not outlive their rules.

## Baseline implementation

[baseline.py](baseline.py) drops everything and decides on demand.

## Optimized implementation

[optimized.py](optimized.py): `RuleRefresh.get` answers with the decision in force and its
version; `redo` spends the rest of the period's budget: asked-for keys, then strict ones, then the
oldest. `counts` shows progress and `export` with `stored=` resumes it.

## Usage

```python
from velopt.caching import RuleRefresh

refresh = RuleRefresh(lambda key, version: f"{key}/{version}", budget=1, period=60)
refresh.get("a")
refresh.set_version(2)
old = refresh.get("a")
assert (old.value, old.current) == ("a/1", False)
assert refresh.redo() == 1
assert refresh.get("a").value == "a/2"
```

## Benchmark

```bash
velopt bench caching.redo_within_budget --quick
```

Stored decisions, a change of rules and steady requests, against dropping everything. The most
decisions made in one tick and the answers given under old rules are reported.

## Time complexity

`get` is O(1); `redo` and `counts` are O(stored decisions).

## Space complexity

One entry per decision.

## Trade-offs

- For some time answers follow old rules.
- With a small budget and frequent changes, keys that nobody asks for may wait very long.
- If remaking everything is cheap, drop and remake.

## Limitations

- In memory; persist what `export` returns to survive a restart.
- A strict decision is remade inside `get` if the budget allows, otherwise withheld.
- Call `redo` regularly; nothing runs by itself.
- Thread-safe; two threads may decide the same key twice.

## Tests

`tests/caching/redo_within_budget` covers the budget, the order, strict decisions, rules changing
during a redo, failures, resuming and counts.
