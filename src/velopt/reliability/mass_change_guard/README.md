# Guard against mass deletion

`reliability.mass_change_guard`

## Problem

A sync removes what its source no longer has. One night the source cannot be reached, a folder is
not mounted, or a permission is missing, and the listing comes back empty without an error. The sync
does as it was told and deletes everything.

## When to use it

- Deletions are derived from what is missing in a listing.
- They are expensive or impossible to undo.
- Normally only a small part goes in one run.

## Approach

Judge the size of the deletion before doing it. A few items always pass. Above a share of what
exists, or above a number, the whole set waits until it is confirmed. The confirmation names a digest
of the set, so it cannot let another set pass by accident.

## Baseline implementation

[baseline.py](baseline.py) computes the difference, which the caller deletes.

## Optimized implementation

[optimized.py](optimized.py), function `guard_deletions(existing, present, policy)`, computes the
same difference and returns a `DeletionDecision`:

| Policy | Default | Meaning |
|---|---|---|
| `minimum` | 10 | up to this many deletions always pass |
| `max_share` | 0.2 | above this share of the existing items, wait |
| `max_count` | 1000 | above this number, wait; `None` for no limit |
| `confirm_by_repeat` | `False` | the same set, seen in two runs in a row, passes |

A set that waits passes when its `digest` is given as `confirmation`. With `confirm_by_repeat`,
store the digest after each run and give it as `previous` in the next one.

## Usage

```python
from velopt.reliability import DeletionPolicy, guard_deletions

held = {f"doc-{number}" for number in range(100)}
policy = DeletionPolicy(max_share=0.1, minimum=5)

decision = guard_deletions(held, present=[], policy=policy)
if decision.allowed:
    held -= decision.delete
else:
    print(decision)  # alert somebody, with the digest

confirmed = guard_deletions(held, [], policy, confirmation=decision.digest)
print(confirmed.allowed, confirmed.reason)
```

Run the example with `velopt demo reliability.mass_change_guard`.

## Benchmark

```bash
velopt bench reliability.mass_change_guard --quick
```

A series of runs in which the source sometimes looks empty or half gone. Every run that is not held
back must delete exactly what the baseline deletes. Reported are the items lost by accident and the
runs held back. The time shows what the guard costs.

## Time complexity

O(n) for the difference, as in the baseline, plus sorting and hashing the ids to delete.

## Space complexity

O(n) for the set of existing ids.

## Trade-offs

- A real clean-up has to be confirmed by somebody, and until then the old items stay.
- `confirm_by_repeat` saves that work, but an outage that lasts over two runs looks the same twice.
  Use it only if the runs are further apart than your outages.
- When deletions are soft and easy to undo, the guard brings little.

## Limitations

- **Sets up to `minimum` pass even if they are all there is.** Set `minimum=0` for small but
  precious collections.
- Many runs that each delete a little less than the limit are not noticed.
- A listing that fails with an error must not reach this function at all: do not turn errors into
  empty lists.
- Changes and additions are not judged.
- The function keeps no state and deletes nothing. Storing digests, and making sure that nothing
  changes between decision and deletion, is up to the caller. Safe from any thread.
- `ValueError` for a share outside 0 to 1 or a negative number.

## Tests

`tests/reliability/mass_change_guard` compares the set with the baseline, checks the limits exactly
at their edges, and covers confirmations of another set, repeated sets, the order of ids, and ids
that differ only in how they are cut.
