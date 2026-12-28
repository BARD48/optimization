# Compiled once per content

`caching.compiled_cache`

## Problem

A schema, a pattern or a template is compiled before it is used, and compiling takes much longer
than using it. If it comes with each request, or from a database, there is no fixed place in the
code to compile it once. Invalid ones are the worst case: nothing is kept, so the same mistake is
found again each time.

## When to use it

- The source is data: sent by a client, stored by a user, built at run time.
- The same few sources come back.
- Compiling depends only on the source and the options.

## Approach

Use the content of the source as the key. An equal schema in a new dictionary then finds the
compiled object. Keep a limited number, and remember errors like results.

## Baseline implementation

[baseline.py](baseline.py) compiles at each call.

## Optimized implementation

[optimized.py](optimized.py):

1. The key is a digest of the source. The standard module `marshal` writes the source with types
   and lengths for it, quickly and without ambiguity, so `{"minimum": 1}` and `{"minimum": "1"}`
   differ. The cache does not hold on to the source.
2. The options, for example the flags of a pattern, are part of the key with their types.
3. An exception of a type listed in `errors` is stored and raised again at each call. A copy
   without a traceback is stored, because a traceback keeps the variables of its callers alive.
4. The number of entries is bounded, valid and invalid together; the least recently used goes
   first.

## Usage

```python
import re
from velopt.caching import CompiledCache

patterns = CompiledCache(re.compile, max_entries=500)
assert patterns.get(r"\d+").search("room 12").group() == "12"
assert patterns.get(r"\D+", flags=re.ASCII) is patterns.get(r"\D+", flags=re.ASCII)

for _ in range(2):
    try:
        patterns.get("(")  # compiled at the first call only
    except re.error as error:
        print(error)
print(patterns.stats())
```

`re.compile` stands for any compiler here. [benchmark.py](benchmark.py) contains `compile_schema`,
a small compiler for a part of JSON Schema, as a second one.

## Benchmark

```bash
velopt bench caching.compiled_cache --quick
```

Rows are checked against schemas that arrive as new dictionaries, one of them invalid. The
verdicts must be equal; time and the number of compilations (`compiled`) are compared.

## Time complexity

O(size of the source) per call for the digest. Compiling happens once per different source and
options, as long as the entry is kept.

## Space complexity

At most `max_entries` compiled objects or errors.

## Trade-offs

- **Compiling must be clearly more expensive than the digest.** If a source compiles in a few
  steps, the cache brings nothing or is slower. For a source that is a constant in your code,
  compile once and keep the object in a variable.
- `re.compile` already keeps some hundred compiled patterns, but not the invalid ones, and all
  code in the process shares that limit. Use this cache for patterns with a limit of their own.
- If the source has a version or an identifier that you can trust, use it as the key and save the
  digest.

## Limitations

- Two mappings with their names in another order count as different sources. This costs one more
  compilation, never a wrong result.
- Sources may hold text, numbers, `None`, bytes, lists, tuples and dictionaries, but no subclasses
  and no other objects; those raise `TypeError`.
  Options must be hashable. An option passed by name and one left at its default are different
  keys.
- All callers share the compiled object. It must not change when it is used.
- The compiled object must not refer to the source, if somebody can change the source afterwards.
- An error whose class cannot be copied is stored and raised as the same object.
- Do not list errors in `errors` that can go away by themselves, such as a failed download.
- `ValueError` if `max_entries` is below 1. Thread-safe.

## Tests

`tests/caching/compiled_cache` covers equal sources in new objects, sources and options that look
alike, remembered errors with all their attributes and without references to callers, other errors
that are not remembered, eviction, threads, and the demonstration compiler.
