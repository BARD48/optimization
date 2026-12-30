# Name groups in records, resolve them when asked

`database.late_bound_groups`

## Problem

Each record lists everybody who may see it. One person joins one team, and every record that lists
the team's members has to be written again, and indexed again.

## When to use it

- Rights are given to groups, groups are nested, and memberships change often.
- One group appears on many records.

Take `database.precompute_on_write` for the opposite case: an answer that changes rarely, is asked
often, and costs much to work out. Here the change is what costs.

## Approach

A record holds the names of the groups it allows and denies, as given. When somebody asks, collect
their groups and all groups above them, once, and test for overlap. A deny wins.

## Baseline implementation

[baseline.py](baseline.py) expands each record to its readers and recomputes the records that list
a changed group, directly or through a parent.

## Optimized implementation

[optimized.py](optimized.py): `GroupResolver.principals(identity)` walks the memberships level by
level, one lookup per level, stops at names already seen (so cycles end), and may keep the result
for `ttl` seconds. `may_see(principals, allow, deny)` is the test. An unknown identity has no
principals and sees nothing. Above `max_groups` the request is refused with `TooManyGroups`; a
shortened list would hide or, for a deny, reveal records.

In a search, pass the principals as one parameter, for example on PostgreSQL arrays with a GIN
index: `allow && %s AND NOT deny && %s`.

## Usage

```python
from velopt.database import GroupResolver, may_see

member_of = {"ada": ["sales"], "sales": ["staff"], "staff": []}
resolver = GroupResolver(
    direct=member_of.get,
    parents=lambda groups: {group: member_of.get(group, []) for group in groups},
    ttl=30,
)
held = resolver.principals("ada")
print(sorted(held), may_see(held, allow=["staff"], deny=["contractors"]))
```

## Benchmark

```bash
velopt bench database.late_bound_groups --quick
```

Eight membership changes, each followed by a search, with the same visible records from both.
`records_rewritten_per_change` is the point.

## Time complexity

A change costs O(1) writes instead of O(records listing the group). A request costs one lookup per
level of nesting, O(groups of the caller), plus the overlap test on each candidate record.

## Space complexity

O(groups) per cached caller; records hold the names they were given, not every reader.

## Trade-offs

- Every search does a little more work. If memberships hardly change and searches are many, expanded
  lists can be the better choice.
- A long list of principals makes the overlap condition less selective and the index slower.
- With a cache, a removed right stays effective for up to `ttl` seconds, unless `invalidate` is
  called where memberships are changed (in every process that caches).

## Limitations

- Identities and groups share one name space; prefix them.
- Deny is looked up in the same set: a deny on a parent group applies to all members below.
- Thread-safe; two threads may load the same identity at once. Loader errors pass through.
- `TooManyGroups` above the bound, `ValueError` for bad settings.

## Tests

`tests/database/late_bound_groups` compares visibility with full expansion on random nested graphs
with cycles, and covers deny, unknown identities, the bound, the cache lifetime with a fake clock,
invalidation during a load, and eviction.
