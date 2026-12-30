# One or many

`memory.single_or_many`

## Problem

`dict[str, list]` makes a list for every key. When most keys have one value, most of the memory
goes to lists of length one: a list object, its separate item array and its spare room, for a
single reference.

## When to use it

- Grouping or indexing where the large majority of keys has exactly one value.
- The map is held for long, and has many keys.

## Approach

Keep a lone value in the dictionary itself. Make a list when the second value arrives. Hide the
two shapes behind one accessor that always gives a tuple.

## Baseline implementation

[baseline.py](baseline.py) uses `defaultdict(list)`.

## Optimized implementation

[optimized.py](optimized.py), `OneOrMany`:

1. `add(key, value)` stores the bare value for a new key and a private list type from the second
   value on.
2. `map[key]` and `map.get(key)` return a tuple in both cases, in the order of adding.
3. The list type is private to the module. A value that is a tuple, a list or `None` is therefore
   never taken for "several values".

Mixing the two shapes by hand, without such an accessor, is a well-known source of bugs: every
caller has to remember the check, and it fails for values that are lists themselves.

## Usage

```python
from velopt.memory import OneOrMany

phones = OneOrMany([("anna", "111"), ("ben", "222")])
phones.add("ben", "333")

print(phones["anna"], phones["ben"], phones.get("cem"))
for name, numbers in phones.items():
    print(name, len(numbers))
```

Run the example with `velopt demo memory.single_or_many`.

## Benchmark

```bash
velopt bench memory.single_or_many --quick
```

Rows are grouped by a key that is unique for nine keys in ten, then keys are looked up, some of
them absent. `held_bytes` is the point of the comparison.

## Time complexity

`add` is O(1), as with lists. Reading a key is O(its values), because it builds a tuple.

## Space complexity

A key with one value costs only its dictionary entry. A key with several costs a list, as before.

## Trade-offs

- When most keys have several values, this saves nothing and adds a type check to each call.
- `add` is Python code, while `defaultdict(list)` appends in C. Building is somewhat slower.
- Every read makes a tuple. Do not call it in a loop for the same key.

## Limitations

- Values can be added but not removed or replaced one by one.
- `map[key]` raises `KeyError` for an unknown key and never creates it; `get` returns `()`.
- Concurrent readers are safe. Adding needs a lock when several threads do it.

## Tests

`tests/memory/single_or_many` compares random groups with the dictionary of lists, and covers
order, duplicates, `None`, values that are tuples or lists, and absent keys.
