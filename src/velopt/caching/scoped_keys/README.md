# Cache keys that name their scope

`caching.scoped_keys`

## Problem

Two mistakes make a cache answer with somebody else's value. A caller forgets a part of the key:
the tenant, the permissions, a setting, the version of the code. Or two different keys become the
same text: `f"{a}:{b}"` is `a:b:c` for both `("a", "b:c")` and `("a:b", "c")`, and `1` and `"1"`
look alike.

## When to use it

- One cache serves several tenants, users or roles.
- Values depend on settings or on a version that callers easily forget.
- Parts of the key come from outside and may contain any character.

## Approach

Do not leave it to the callers. The cache asks for the scope of the running request itself and
refuses to work without one. Each part of the key is written with its type and its length, so no
two keys have the same bytes.

## Baseline implementation

[baseline.py](baseline.py) joins the tenant and the parts with colons, as most code does. The role
and the version are forgotten.

## Optimized implementation

[optimized.py](optimized.py):

1. `scoped_key(scope, *parts)` writes each value as type, length, content. Containers are written
   as type, number of items, items. No encoding is the beginning of another one, so a sequence of
   them can be read in one way only.
2. Mappings and sets are sorted by their encoded items, so their order does not matter.
3. `ScopedCache` calls `current()` on each access and adds the result to the key. The fields of
   the scope are declared once; a scope with a missing, a further or an empty field raises
   `NoScope`.

## Usage

```python
from contextvars import ContextVar
from velopt.caching import ScopedCache, scoped_key

scope = ContextVar("scope", default=None)  # set once per request, by the framework
cache = ScopedCache({}, fields=("tenant", "role", "version"), current=scope.get)

scope.set({"tenant": "acme", "role": "admin", "version": 7})
cache.set(("report", 2024), "all figures")
assert cache.get(("report", 2024)) == "all figures"

scope.set({"tenant": "acme", "role": "guest", "version": 7})
assert cache.get(("report", 2024)) is None

assert scoped_key({"tenant": 1}, "a", "b:c") != scoped_key({"tenant": 1}, "a:b", "c")
```

The store can be any mapping with `bytes` keys. For a server with a limit on the length of keys,
store under `hashlib.sha256(key).digest()`.

## Benchmark

```bash
velopt bench caching.scoped_keys --quick
```

Both caches answer the same requests, chosen so that joined keys are right too. Besides the time,
`pairs_mixed_up` counts how many pairs of a fixed list of different requests get the same key.

## Time complexity

O(length of the scope and the key), as for the baseline, plus sorting for mappings and sets.

## Space complexity

A key holds the scope and all parts, so it is a little longer than the joined text.

## Trade-offs

- **It is slower than joining strings.** Building the key is Python code for each part. This
  technique buys correctness, not time; it pays when the cached work is worth much more than the
  key.
- A larger scope means fewer hits, because values are no longer shared between roles or versions.
  That is the purpose. Put only what the value really depends on into the scope.
- If keys are fixed, internal and of one type, a plain tuple `(tenant, role, key)` in a dictionary
  is unambiguous as well, except that `1`, `1.0` and `True` are equal.
- Callers who may read exactly the same items can share answers: use a digest of that set as part of
  the scope. The digest must not depend on the order of the items, and the set must be computed
  under the access rules themselves, not from a role or a group that only approximates them.

## Limitations

- It separates what the scope names. A condition that nobody puts into the scope is still missing.
- Only plain values are allowed; anything else is a `TypeError` instead of a key made of a memory
  address. Convert dates and identifiers to text first.
- An `int` and a `float` of equal value are different keys, and so are a list and a tuple.
  Subclasses, such as an `IntEnum`, are written like their base type.
- `NoScope` is a `LookupError`. It is raised for reads too: a miss would hide the mistake.
- As thread-safe as the store. A `ContextVar` keeps the scopes of threads and tasks apart.

## Tests

`tests/caching/scoped_keys` compares the keys of every pair of a list of hard values and of random
nested ones, and covers forgotten, additional and empty fields, and requests of several scopes in
parallel tasks.
