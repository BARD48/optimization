"""A registry that can list and describe plugins without importing any of them."""

from velopt.memory.light_registry.optimized import Plugin, PluginError, Registry, UnknownPlugin

__all__ = ["Plugin", "PluginError", "Registry", "UnknownPlugin"]
