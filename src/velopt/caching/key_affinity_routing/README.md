# Key affinity routing

`caching.key_affinity_routing`

## Problem

Each replica keeps a cache or other state per key. Round robin sends the next request for a key to
another replica, which does not have it, so the same work is done on every replica and the caches
hold the same popular keys many times.

## When to use it

- Requests carry a key (user, document, conversation) and a replica that saw it answers faster.
- You choose the replica yourself, in a client or a router.

## Approach

Rendezvous hashing: score every replica for the key and take the highest. Skip a replica that is
above its share of running requests.

## Baseline implementation

[baseline.py](baseline.py) takes the replicas in turn.

## Optimized implementation

[optimized.py](optimized.py): `AffinityRouter.route(key)` yields the chosen replica and counts the
request while the block runs. `exclude` passes over replicas that failed, `set_replicas` changes
the set, `ranking` shows the order of preference.

## Usage

```python
from velopt.caching import AffinityRouter

router = AffinityRouter(["a", "b", "c"])
with router.route("user-1") as route:
    first = route.replica
with router.route("user-1") as route:
    assert route.replica == first
with router.route("user-1", exclude={first}) as route:
    assert route.replica != first and not route.preferred
```

## Benchmark

```bash
velopt bench caching.key_affinity_routing --quick
```

Requests with very unequal key popularity on replicas with small caches. The share of cache hits
and the most requests open on one replica are reported.

## Time complexity

O(replicas x log replicas) per request.

## Space complexity

O(replicas).

## Trade-offs

- The load bound spreads a popular key over several replicas, each of which then caches it.
- The loads are those this router sees; several routers do not know of each other.
- Without per-key state round robin or least-loaded is simpler.
- With thousands of replicas scoring all of them is too slow.

## Limitations

- Never rely on affinity for correctness: state must be reachable or rebuildable anywhere.
- All routers need the same names to agree.
- Raises `NoReplica` when none is left, `ValueError` for a load factor below 1.
- Thread-safe.

## Tests

`tests/caching/key_affinity_routing` covers agreement across processes, the share of keys that
move, the load bound, exclusion, concurrent use and errors.
