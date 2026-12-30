# Published versions, expanded once

`caching.immutable_versions`

## Problem

Documents, workflows or templates are stored in versions. Once a version is published it does not
change, yet each request parses it and puts its references, defaults and shared blocks together
again. A normal cache with an expiry would throw the result away for no reason, and a cached
object that one caller changes is wrong for all others.

## When to use it

- Versions are immutable after publication, and requests name the version.
- Expanding costs much more than hashing the stored content.
- Drafts, which still change, go through the same code.

## Approach

Keep the expanded form of published versions without an expiry, share it read-only, and check that
a version really never changes. Do not keep drafts at all.

## Baseline implementation

[baseline.py](baseline.py) expands the content for each request.

## Optimized implementation

[optimized.py](optimized.py):

1. The key is the name and the version. The first request expands the content; later ones get the
   same object.
2. `freeze` turns the result into proxies, tuples and frozen sets, at every level. An attempt to
   change it is a `TypeError` where it happens, not a riddle in another request. Types that cannot
   be protected are refused.
3. A digest of the content is stored with the result and compared at each call. If a published
   version comes with another content, `VersionConflict` is raised instead of an answer that may
   be the wrong one.
4. With `published=False` the content is expanded and nothing is stored.
5. The number of versions is bounded; the least recently used one goes first and can be made
   again.

## Usage

```python
import json
from velopt.caching import VersionedCache
from velopt.caching.immutable_versions import thaw

flows = VersionedCache(json.loads, max_entries=500)
stored = '{"title": "import", "steps": [{"run": "read"}, {"run": "write"}]}'

flow = flows.get("import", 3, stored, published=True)
assert flow["steps"][0]["run"] == "read"
assert flows.get("import", 3, stored, published=True) is flow

draft = thaw(flow)  # a copy that may be changed
draft["steps"].append({"run": "mail"})
assert len(flow["steps"]) == 2
```

## Benchmark

```bash
velopt bench caching.immutable_versions --quick
```

Workflows with shared blocks are asked for by version, among them a draft. What the requests read
from the result must be equal; time and the number of expansions (`expanded`) are compared.

## Time complexity

O(size of the stored content) per call, for the digest. Expanding and freezing happen once per
version while it is kept.

## Space complexity

At most `max_entries` expanded versions.

## Trade-offs

- The first request of a version pays for expanding **and** freezing. A version that is asked for
  once gets slower.
- The content must be at hand at each call for the check. If loading it is the expensive part, ask
  for a digest of the stored version instead, and pass that as `content` to an `expand` that loads
  it.
- Code that changes the object it was given must take a copy with `thaw` first, which costs about
  as much as freezing.

## Limitations

- Read-only means: not by accident. Python offers no protection against intent.
- `freeze` accepts dictionaries, lists, tuples, sets, text, bytes, numbers and `None`; others
  raise `TypeError`. Lists and named tuples come back as tuples, and `json.dumps` does not take
  proxies: use `thaw`.
- `VersionConflict` (a `ValueError`) is only possible while the version is kept. After it was
  pushed out, or in another process, there is nothing to compare with.
- If `expand` depends on anything but the content, on another version for example, that must be
  immutable too.
- Exceptions of `expand` reach the caller, and nothing is stored. `ValueError` if `max_entries` is
  below 1.
- Thread-safe.

## Tests

`tests/caching/immutable_versions` covers sharing, protection at every level against changes to
the result and to the original, drafts, conflicts, also between two threads, failures, eviction,
and `freeze` and `thaw` as opposites.
