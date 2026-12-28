"""The usual way: the registry holds the classes, so every plugin is imported to fill it."""

from __future__ import annotations

from collections.abc import Iterator
from importlib import import_module
from typing import Any

from velopt.memory.light_registry.optimized import Plugin, UnknownPlugin


class EagerRegistry:
    """The same questions, answered from imported objects."""

    def __init__(self, *plugins: Plugin) -> None:
        self._plugins = {plugin.name: plugin for plugin in plugins}
        self._objects = {plugin.name: self._import(plugin) for plugin in plugins}

    @staticmethod
    def _import(plugin: Plugin) -> Any:
        """What ``from module import attribute`` at the top of the registry's file does."""
        module, _, attribute = plugin.target.partition(":")
        return getattr(import_module(module), attribute)

    def __iter__(self) -> Iterator[Plugin]:
        return iter(self._plugins.values())

    def load(self, name: str) -> Any:
        if name not in self._objects:
            raise UnknownPlugin(f"there is no plugin {name!r}")
        return self._objects[name]
