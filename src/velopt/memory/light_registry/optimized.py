"""Names and descriptions of plugins now, their code when somebody asks for one.

A registry that maps names to classes has to import every plugin, with all their libraries, before
it can answer which names exist. This one holds text: a description and where the object is.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from importlib import import_module
from typing import Any


class UnknownPlugin(LookupError):
    """No plugin has this name. The message lists those that exist."""


class PluginError(RuntimeError):
    """A known plugin could not be loaded. The message names it; the cause is chained."""


@dataclass(frozen=True, slots=True)
class Plugin:
    """What is known about a plugin without loading it."""

    name: str
    target: str
    description: str = ""


class Registry:
    """Plugins by name. A target is ``"package.module:attribute"``.

    Fill it once at start; after that it can be used from several threads.
    """

    def __init__(self, *plugins: Plugin) -> None:
        self._plugins: dict[str, Plugin] = {}
        self._loaded: dict[str, Any] = {}
        for plugin in plugins:
            self.add(plugin.name, plugin.target, plugin.description)

    def add(self, name: str, target: str, description: str = "") -> None:
        """Register a plugin. A name that is taken or a malformed target is a ``ValueError``."""
        module, colon, attribute = target.partition(":")
        if not colon or not all(p.isidentifier() for p in f"{module}.{attribute}".split(".")):
            raise ValueError(
                f"{name}: the target must be 'package.module:attribute', not {target!r}"
            )
        if name in self._plugins:
            raise ValueError(f"{name} is registered already, as {self._plugins[name].target}")
        self._plugins[name] = Plugin(name, target, description)

    def __iter__(self) -> Iterator[Plugin]:
        """All plugins in the order they were added. Loads nothing."""
        return iter(self._plugins.values())

    def __len__(self) -> int:
        return len(self._plugins)

    def __contains__(self, name: object) -> bool:
        return name in self._plugins

    def describe(self, name: str) -> Plugin:
        """What is known about one plugin. Loads nothing."""
        try:
            return self._plugins[name]
        except KeyError:
            known = ", ".join(sorted(self._plugins)) or "none"
            raise UnknownPlugin(f"there is no plugin {name!r}; known: {known}") from None

    def load(self, name: str) -> Any:
        """Import the plugin's module if needed and return the object. Remembered once it worked."""
        plugin = self.describe(name)
        if name not in self._loaded:
            module, _, attribute = plugin.target.partition(":")
            try:
                found: Any = import_module(module)
                for part in attribute.split("."):
                    found = getattr(found, part)
            except Exception as error:  # a plugin's module can fail in any way while it runs
                raise PluginError(f"plugin {name!r} ({plugin.target}): {error!r}") from error
            self._loaded[name] = found
        return self._loaded[name]

    def verify(self) -> list[str]:
        """Load every plugin and return what is wrong, or an empty list.

        This is for a test: a reference is text, so nothing else notices a renamed class.
        """
        problems = []
        for name in self._plugins:
            try:
                self.load(name)
            except PluginError as error:
                problems.append(str(error))
        return problems
