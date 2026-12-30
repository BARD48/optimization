# Overlay view

`memory.overlay_view`

## Problem

A call needs the shared settings with two of them changed. The usual way copies all settings and
writes the two into the copy. With large settings and many calls at a time, most of the memory and
time goes into copies of which a few entries are read.

## When to use it

- Settings, defaults or lookup tables are large, and each call overrides a few entries.
- A call reads some of them, not all.
- The code that reads them accepts any mapping, not only a `dict`.

## Approach

Do not merge. Keep a reference to the shared settings and one to the overrides, and look into the
overrides first for each read.

## Baseline implementation

[baseline.py](baseline.py), `merged`, copies the settings and updates the copy. With `nested=True`
it copies only those inner mappings that have overrides.

## Optimized implementation

[optimized.py](optimized.py), `Overlay`:

1. A read looks into the overrides, then into the base. Length, iteration order, `in` and `==` are
   those of the merged copy.
2. With `nested=True`, an override that is a mapping is laid over the mapping below it, at any
   depth. Without it, the override replaces the whole inner mapping, as `dict.update` does.
3. There is no method to write, and inner mappings are handed out as views too, so a call cannot
   change the shared settings by mistake.
4. A `defaultdict` below gets no new entries by being read.
5. `repr` shows only the number of entries, because settings may hold secrets.

**Later changes of the base are visible** in the view. A frozen view would need the copy that this
technique avoids. If settings must not change during a call, build a new settings object for each
change and replace the shared reference; calls that are running keep the object they started with.

## Usage

```python
from velopt.memory import Overlay

settings = {"http": {"timeout": 10, "retries": 3}, "language": "en"}
mine = Overlay(settings, {"http": {"timeout": 60}}, nested=True)
print(mine["http"]["timeout"], mine["http"]["retries"], mine["language"])
print(mine == {"http": {"timeout": 60, "retries": 3}, "language": "en"})
print(mine.to_dict())  # a real copy, for code that insists on a dict
print(settings["http"]["timeout"])  # unchanged
```

Run the example with `velopt demo memory.overlay_view`.

## Benchmark

```bash
velopt bench memory.overlay_view --quick
```

Many calls with three nested overrides each read about a dozen settings. The values read must be
equal. The data sets differ in the size of the settings, which is what decides.

## Time complexity

O(1) to make a view, and up to four dictionary lookups for each level that is read. Length and
iteration are O(overrides) and O(all entries). The copy is O(entries of the base), then one lookup
for each level.

## Space complexity

Two references and a flag for each view. The copy needs a table of the size of the base for each
call.

## Trade-offs

- **For small settings the copy is quicker.** Every read through the view is a call of a Python
  method, and a copied dictionary is read at full speed. The view pays when the settings are large
  and a call reads few of them; the smallest data set of the benchmark shows the other case.
- Take an inner mapping once, `http = settings["http"]`, if you read several of its entries. Each
  `settings["http"]` makes a new small view.
- For flat settings `collections.ChainMap` from the standard library does nearly the same. It does
  not merge inner mappings, writes go into its first mapping, and `len` builds the union of all
  keys each time.
- Views on views get slower with each layer.

## Limitations

- Only mappings are protected. A list or an object in the settings is handed out as it is: do not
  change it.
- An override can replace an entry, not remove it. `None` is a value like any other.
- A view is not a `dict`: `json.dumps` and `isinstance(x, dict)` do not accept it. Use `to_dict()`,
  which also copies the inner mappings.
- `TypeError` if one side is not a mapping, and for an attempt to write. `KeyError` for a missing
  key.
- Safe to read from several threads and tasks. As with a dictionary, adding entries to the base
  while somebody iterates over it is an error.

## Tests

`tests/memory/overlay_view` compares every way of reading with the merged copy on random nested
settings, also with views on views, and covers writes at every depth, later changes, defaultdicts,
other kinds of mappings, empty sides and hidden values.
