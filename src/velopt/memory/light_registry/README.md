# Light registry

`memory.light_registry`

## Problem

A registry that maps names to classes has to import every class. Asking "which exporters are there?"
then loads all of them, with every library they use, in each process that shows the list or checks
a setting.

## When to use it

- Exporters, parsers, back ends, commands: many implementations behind names, few used in a process.
- The names or descriptions are needed in places that never run a plugin: help texts, forms,
  validation of settings.

## Approach

Keep what is needed for listing as plain text, apart from the code. Keep the code as a reference,
`"package.module:attribute"`, and import it when it is asked for.

## Baseline implementation

[baseline.py](baseline.py) imports each plugin while the registry is filled.

## Optimized implementation

[optimized.py](optimized.py), `Registry`:

1. `add(name, target, description)` checks the form of the reference and that the name is free.
2. Iterating, `len`, `in` and `describe(name)` answer from the text.
3. `load(name)` imports the module, fetches the attribute and remembers it.
4. An unknown name raises `UnknownPlugin` with the names that exist. A failing import raises
   `PluginError` with the plugin's name and target, and the original error as its cause.
5. `verify()` loads everything and returns the problems, for a test.

## Usage

```python
from velopt.memory import Registry

codecs = Registry()
codecs.add("json", "json:dumps", "JSON text")
codecs.add("fraction", "fractions:Fraction.from_float", "exact ratio")

print([plugin.name for plugin in codecs])  # imports nothing
print(codecs.load("json")([1, 2]))

assert codecs.verify() == []  # belongs in a test
```

Run the example with `velopt demo memory.light_registry`.

## Benchmark

```bash
velopt bench memory.light_registry --quick
```

A registry of generated plugins is filled and listed, and one plugin is used. `plugins_loaded`
counts how many modules that took.

## Time complexity

Filling and listing are O(plugins) without any import. The first `load` of a plugin costs its import,
later ones a dictionary lookup.

## Space complexity

A few strings for each plugin, and the modules of the plugins that were used.

## Trade-offs

- **A reference is text**, so an editor does not rename it and a linter does not check it. Call
  `verify()` in a test, or a mistake waits for its first user.
- The first user of a plugin waits for its import. Load the ones you know you need at the start.
- For a few plugins without heavy libraries, a dictionary of classes is simpler.
- Plugins of separately installed packages are better found through entry points
  (`importlib.metadata`), which work by the same idea.

## Limitations

- Targets are imported and used, so they must come from your own code and never from user input.
- A failed `load` is not remembered; the next call tries again.
- `UnknownPlugin` is a `LookupError`, `PluginError` a `RuntimeError`, and wrong registrations raise
  `ValueError`.
- Loading from several threads is safe. Add all plugins before the threads start.

## Tests

`tests/memory/light_registry` shows that listing loads nothing, and covers unknown names, broken
modules, missing attributes, retry after a failure, wrong registrations and threads.
