# Fixed limits

`reliability.fixed_limits`

## Problem

A service has good defaults, and a request may bring options of its own: language, page size, time
limit. All go through the same merge, so a request can also ask for a million rows, an hour of time,
or names that are not masked. Each such field gets its own `if` somewhere, until one is forgotten.

## When to use it

- Options come from outside: requests, customers, plug-ins, a generated plan.
- Some settings protect the service or its data, and others are a matter of taste.

## Approach

Write the rule next to the setting: free, fixed, or only to be changed in the safe direction. Check
all rules in the single function that merges options. A limit then can be tightened by anybody and
widened by nobody.

## Baseline implementation

[baseline.py](baseline.py) replaces every setting that the options name.

## Optimized implementation

[optimized.py](optimized.py):

1. Settings are a frozen dataclass. `fixed()`, `only_down()` and `only_up()` stand in place of
   `field()`; a field without any of them is free.
2. `merge_options(settings, options)` returns new settings, or raises `OptionRefused` with the
   `path` of the option, such as `network.timeout_s`. Nothing is applied by halves.
3. Names that do not exist are refused. A misspelt limit is not ignored in silence.
4. Types are exact, because in Python `True` is also 1 and `nan` is neither above nor below any
   limit. Only a whole number for a `float`, and a list for a tuple or a set, are converted.
5. `None` means "no limit". It can be replaced by a limit, never the other way round.
6. The result can be the base of the next merge: service, customer, request. Each level can only
   narrow what the level before has left.

## Usage

```python
from dataclasses import dataclass, field

from velopt.reliability import OptionRefused, fixed, merge_options, only_down, only_up


@dataclass(frozen=True)
class Network:
    timeout_s: float = only_down(30.0)


@dataclass(frozen=True)
class Settings:
    language: str = "en"
    max_rows: int = only_down(1000)
    hide_names: bool = only_up(True)  # can be switched on, not off
    region: str = fixed("north")
    network: Network = field(default_factory=Network)


settings = merge_options(Settings(), {"max_rows": 50, "network": {"timeout_s": 5}})
print(settings)

for options in ({"max_rows": 10**6}, {"network": {"timeout_s": "1"}}, {"hide_name": False}):
    try:
        merge_options(Settings(), options)
    except OptionRefused as error:
        print(error.path, "|", error.reason)
```

## Benchmark

```bash
velopt bench reliability.fixed_limits --quick
```

Options of many requests, of which some try to widen a limit. Compare how many succeed. The time
shows what the checks cost for each request.

## Time complexity

Linear in the number of settings and of options.

## Space complexity

One new object for each level of settings that is changed. Rules and types are read once for each
class.

## Trade-offs

- Whoever has a good reason for more than the limit cannot have it through options. Give such
  callers another base, chosen by who they are and not by what they send.
- A request that asks for too much fails instead of being cut down in silence. If you prefer the
  latter, catch the error and drop the option by its `path`.
- For options that all come from your own code, `dataclasses.replace()` is enough.

## Limitations

- It checks directions and types, not sense: `max_rows` of -5 is lower than 1000. Put such checks in
  `__post_init__`; their `ValueError` comes back as `OptionRefused`.
- `only_down()` and `only_up()` are for numbers, booleans and frozen sets.
- Types: `bool`, `int`, `float`, `str`, `None`, `Literal`, `tuple[X, ...]`, `frozenset[X]`, unions
  of them, and nested frozen dataclasses. Others raise `TypeError`. If the module has
  `from __future__ import annotations`, a type must be a name that the module knows.
- The limits hold only if the code uses the merged settings and never the raw options.
- Immutable results and no shared state: safe to use from any thread or task.

## Tests

`tests/reliability/fixed_limits` tries to widen each kind of limit, sends wrong types for each type
of field, and covers unknown names, nested settings, several levels, random merges, and that neither
the base nor the result can be changed.
