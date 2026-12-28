# Account for every shared container

`measurement.cache_scope_inventory`

## Problem

A dictionary at module level, a cached function or a registry on a class is shared by every request
in the process. If it holds values of one tenant, another gets them. Review by eye finds the caches
people remember, not the one they forgot.

## When to use it

- A process serves several tenants, users or configurations.
- You want a test that fails when somebody adds a new shared container.

Take `caching.scoped_keys` to make one cache safe; this check is how you find the caches that are
not.

## Approach

Read the source, list everything that lives as long as the process and can be changed, and require
for each one a scope or a written reason. Report reasons that no longer fit anything.

## Baseline implementation

[baseline.py](baseline.py) searches for module level names that contain "cache".

## Optimized implementation

[optimized.py](optimized.py): `find_shared_containers(sources, listed)` with `ast`. It finds module
and class level containers, `cache` and `lru_cache` functions, mutable default arguments, and
containers of objects created once at module level. `scoped` names your own scope-aware types. A
constant passes if its name is upper case or `Final`, it is not empty and nothing writes through
that name anywhere in the sources.

In a test: `assert not find_shared_containers(read_sources(package_dir), REASONS).problems`.

## Usage

```python
from velopt.measurement import find_shared_containers

sources = {"app": "COLOURS = ['red']\n_users = {}\n_names = {}\n"}
reasons = {"app:_names": "public names of the plans, the same for everybody"}
for problem in find_shared_containers(sources, reasons).problems:
    print(problem)
```

## Benchmark

```bash
velopt bench measurement.cache_scope_inventory --quick
```

Generated modules with four shared containers each, of several shapes.
`shared_containers_found` shows how many a search by name misses.

## Time complexity

O(total source size + listed entries).

## Space complexity

The syntax trees of all sources.

## Trade-offs

- A reason has to be written for every legitimate one. In a large old code base the first list is
  work.
- Matching writes by name is coarse on the safe side: a write to any variable of the same name
  makes a constant count as written.
- It is a source check. A test that serves two tenants one after the other proves more, for the
  paths it runs.

## Limitations

- Not seen: containers from factories it does not know, `setattr`, changes through an alias or by
  a function that receives the container, objects that are stored for long inside functions,
  classes imported from outside the sources, and C extensions.
- Class names are matched by name; two classes with one name are not told apart.
- A reason is checked to be there, not to be true.
- `SyntaxError` for a file that does not parse. No shared state; safe from any thread.

## Tests

`tests/measurement/cache_scope_inventory` covers each shape, the constant rule, scoped types, stale
and empty entries and reading a package folder.
