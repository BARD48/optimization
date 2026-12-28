# Tenant pools on first use

`database.lazy_pools`

## Problem

With a database for each tenant, a program that opens a pool per tenant at its start holds
connections for everybody, although most tenants are asleep. The start takes long, one tenant whose
server is away can make it fail, and a tenant that moves to another server needs a restart.

## When to use it

- Each tenant, region or customer has a database or credentials of its own.
- Few of them are active at the same time.
- Addresses and passwords change while the program runs.

## Approach

Open a pool when its first user arrives, and let everybody who comes meanwhile wait for the same
opening. Count the users of each pool, so that only a pool without users is ever closed. Close it
after some idle time, or when its place is needed.

## Baseline implementation

[baseline.py](baseline.py) opens every pool at the start and keeps them all until the end.

## Optimized implementation

[optimized.py](optimized.py), `TenantPools`:

- `use(tenant, target)` finds or opens the pool and counts its user before anything is awaited, so
  closing cannot come in between.
- The opening runs in a task of its own. The caller who started it may be cancelled; the others
  still get the pool. If it fails, all who waited see the error and the next caller tries again.
- When `target` is not that of the open pool, a new one is opened, and the old one ends with its
  last user.
- `limit` counts every pool that is not closed yet. At the limit the pool that has been idle for
  longest is closed first, and only then the new one is opened. If all are in use, `TooManyPools` is
  raised.
- `close_idle()` closes what was idle for `idle_seconds`. Call it from a timer.

## Usage

```python
import asyncio

from velopt.database import TenantPools


async def open_pool(
    target,
):  # with psycopg_pool: create an AsyncConnectionPool and await its open()
    print("open", target)
    return {"target": target}


async def close_pool(pool):
    print("close", pool["target"])


async def main():
    pools = TenantPools(open_pool, close_pool, limit=20, idle_seconds=300)
    async with pools.use("tenant-1", "server-a") as pool:
        print(pool["target"])
    async with pools.use("tenant-1", "server-b") as pool:  # it moved
        print(pool["target"])
    await pools.close()


asyncio.run(main())
```

Run the example with `velopt demo database.lazy_pools`.

## Benchmark

```bash
velopt bench database.lazy_pools --quick
```

The same calls for many tenants, one in ten of them active. The answers must be equal.
`connections_at_once` is the peak on the simulated servers.

## Time complexity

O(1) for a pool that is open. O(n) in the number of pools when a place must be found or idle ones
are looked for.

## Space complexity

O(limit) pools, where the usual way needs one for each tenant.

## Trade-offs

- The first request of a tenant waits until its pool is open.
- If nearly all tenants are active all the time, everything is open anyway.
- Where tenants share a server and a login, one pool and a different schema or setting for each
  tenant is better than many pools.

## Limitations

- `TooManyPools` is raised at once; the caller decides whether to wait. A `limit` below the number
  of tenants active at the same time makes pools open and close all the time.
- `target` is compared with `==`. Put everything into it that must lead to a new pool, also the
  password.
- Errors while a pool closes are ignored.
- It limits pools, not connections: multiply by the size of a pool, see
  `database.connection_budget`.
- For one event loop, not for threads. `close()` waits for all users; put a time limit around it if
  they may take long.

## Tests

`tests/database/lazy_pools` covers the shared opening, cancelled and failed openings, a changed
target while the old pool is in use, idle times with a clock of its own and the limit. A random mix
of users, cancels, failures and closing checks after every step that no pool is closed in use,
closed twice, or open beyond the limit.
